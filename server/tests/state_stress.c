/* C11 state/command audit, also registered in CTest.
 * No production hooks or wall-clock sleeps.
 * Build from the repository root (the output directory is git-ignored):
 * cc -std=c11 -D_POSIX_C_SOURCE=200809L -Wall -Wextra -Wpedantic -Werror
 *   -g -O1 -fsanitize=address,undefined -fno-omit-frame-pointer -fno-pie
 *   -Iserver/src server/tests/state_stress.c server/src/state.c
 *   server/src/commands.c server/src/connection.c server/src/protocol.c
 *   server/src/game.c server/src/logger.c -no-pie -o BUILD/state_stress
 * Optional: -DSTATE_STRESS_CALLOC -Wl,--wrap=calloc for init fault injection.
 * Run: state_stress [seed [steps [runs]]] or --pending-disconnect.
 * The latter is an intentionally failing contract regression on b7f1411.
 */
#include "server.h"

#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

enum { PEERS = 24, WIRE_BYTES = 32768, HISTORY = 48, ACCOUNTS = 8, ROOMS = 3 };
typedef struct {
    int fd;
    char wire[WIRE_BYTES];
    size_t size;
} Peer;
static struct {
    Server s;
    Peer peers[PEERS];
    User *users;
    Session *sessions;
    Room *rooms;
    Connection **connections;
} h;
static struct {
    uint64_t checks, commands, frames, bytes, transitions, moves, reconnects;
    unsigned cases;
} totals;
static const char *case_name = "startup";
static uint32_t seed, random_state;
static unsigned step, history_count;
static char history[HISTORY][192];

static void trace(const char *format, ...) {
    va_list args;
    va_start(args, format);
    vsnprintf(history[history_count++ % HISTORY], sizeof(history[0]), format, args);
    va_end(args);
}

static void fail(const char *file, int line, const char *condition) {
    fprintf(stderr, "FAIL %s:%d %s: %s (seed=%" PRIu32 " step=%u now=%.6f)\n",
            file, line, case_name, condition, seed, step, h.s.now);
    unsigned first = history_count > HISTORY ? history_count - HISTORY : 0;
    for (unsigned i = first; i < history_count; ++i)
        fprintf(stderr, "  %s\n", history[i % HISTORY]);
    exit(1);
}
#define CHECK(c) do { ++totals.checks; if (!(c)) fail(__FILE__, __LINE__, #c); } while (0)

static uint32_t rng(void) {
    uint32_t x = random_state;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    random_state = x;
    return x;
}

static void begin(const char *name, int players, int rooms) {
    case_name = name;
    history_count = 0;
    memset(&h, 0, sizeof(h));
    for (int i = 0; i < PEERS; ++i) h.peers[i].fd = -1;
    Config config = {.port = 5000, .max_players = players, .lobby_count = rooms};
    CHECK(server_init(&h.s, &config));
    h.s.now = 1024.0;
    h.users = h.s.users;
    h.sessions = h.s.sessions;
    h.rooms = h.s.rooms;
    h.connections = h.s.connections;
    CHECK(h.s.connection_capacity >= PEERS || players < 4);
    trace("begin %s players=%d rooms=%d", name, players, rooms);
}

static void finish(void) {
    server_destroy(&h.s);
    for (int i = 0; i < PEERS; ++i)
        if (h.peers[i].fd >= 0) CHECK(close(h.peers[i].fd) == 0);
    CHECK(!h.s.users && !h.s.sessions && !h.s.rooms && !h.s.connections);
    server_destroy(&h.s);
    ++totals.cases;
}

static Connection *client(int p) {
    CHECK(p >= 0 && p < PEERS && (size_t)p < h.s.connection_capacity);
    return h.s.connections[p];
}

static void open_peer(int p) {
    CHECK(client(p) == NULL);
    int fds[2];
    CHECK(socketpair(AF_UNIX, SOCK_STREAM, 0, fds) == 0);
    for (int i = 0; i < 2; ++i) {
        int flags = fcntl(fds[i], F_GETFL, 0);
        CHECK(flags >= 0 && fcntl(fds[i], F_SETFL, flags | O_NONBLOCK) == 0);
    }
    Connection *c = malloc(sizeof(*c));
    CHECK(c != NULL);
    connection_init(c, fds[0], h.s.now);
    h.s.connections[p] = c;
    h.peers[p] = (Peer){.fd = fds[1]};
    trace("open peer=%d", p);
}

static void drop_peer(int p) {
    Connection *c = client(p);
    CHECK(c != NULL);
    trace("disconnect peer=%d at=%.6f", p, h.s.now);
    server_disconnect(&h.s, c);
    CHECK(c->session == NULL && c->fd == -1);
    connection_destroy(c);
    free(c);
    h.s.connections[p] = NULL;
    CHECK(close(h.peers[p].fd) == 0);
    h.peers[p].fd = -1;
}

/* Verify the actual received bytes, not the in-memory outgoing queue. */
static void validate_wire(Peer *p) {
    size_t offset = 0;
    while (offset < p->size) {
        CHECK(p->size - offset >= 12);
        CHECK(memcmp(p->wire + offset, "HHTTT", 5) == 0);
        size_t length = 0;
        for (size_t i = 5; i < 11; ++i) {
            unsigned char value = (unsigned char)p->wire[offset + i];
            CHECK(value >= '0' && value <= '9');
            if (i >= 7) length = 10 * length + (size_t)(value - '0');
        }
        CHECK(length + 12 <= p->size - offset);
        CHECK(p->wire[offset + 11 + length] == '\n');
        offset += length + 12;
    }
}

static void clear_wire(void) {
    for (int p = 0; p < PEERS; ++p) h.peers[p].size = 0;
}

static void drain(void) {
    for (int p = 0; p < PEERS && (size_t)p < h.s.connection_capacity; ++p) {
        Connection *c = client(p);
        if (!c || c->remove) continue;
        Peer *peer = &h.peers[p];
        size_t old_size = peer->size;
        unsigned attempts = 0;
        do {
            CHECK(++attempts < WIRE_BYTES);
            CHECK(connection_flush(c, 257, h.s.now));
            for (;;) {
                CHECK(peer->size < sizeof(peer->wire));
                ssize_t n = recv(peer->fd, peer->wire + peer->size,
                                 sizeof(peer->wire) - peer->size, 0);
                if (n > 0) { peer->size += (size_t)n; continue; }
                if (n < 0 && errno == EINTR) continue;
                CHECK(n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK));
                break;
            }
        } while (connection_pending(c));
        CHECK(c->output_size == 0 && c->sent == 0);
        CHECK(c->lobby_offset == SIZE_MAX && c->lobby_length == 0);
        validate_wire(peer);
        totals.bytes += peer->size - old_size;
        for (size_t i = old_size; i < peer->size; ++i)
            if (peer->wire[i] == '\n') ++totals.frames;
    }
}

static bool event(int p, int opcode, const char *payload) {
    Peer *peer = &h.peers[p];
    size_t size = strlen(payload);
    for (size_t offset = 0; offset < peer->size;) {
        const char *frame = peer->wire + offset;
        int op = (frame[5] - '0') * 10 + frame[6] - '0';
        size_t n = 0;
        for (int i = 7; i < 11; ++i) n = n * 10 + (size_t)(frame[i] - '0');
        if (op == opcode && n == size && memcmp(frame + 11, payload, size) == 0) return true;
        offset += 12 + n;
    }
    trace("missing event peer=%d opcode=%d payload=%s", p, opcode, payload);
    return false;
}

static bool in_table(const void *p, const void *table, size_t count, size_t size) {
    uintptr_t ptr = (uintptr_t)p, base = (uintptr_t)table;
    return ptr >= base && ptr - base < count * size && (ptr - base) % size == 0;
}

static void invariants(void) {
    Server *s = &h.s;
    ++totals.transitions;
    CHECK(s->users == h.users && s->sessions == h.sessions && s->rooms == h.rooms);
    CHECK(s->connections == h.connections);
    CHECK(s->account_capacity == ((s->config.max_players < 16) ? 64u : (size_t)s->config.max_players * 4));
    CHECK(s->user_capacity == s->account_capacity + (size_t)s->config.max_players);
    CHECK(s->connection_capacity == (size_t)s->config.max_players * 2 + 16);
    for (size_t i = 0; i < s->user_capacity; ++i) {
        User *u = &s->users[i];
        if (!u->used) continue;
        CHECK(memchr(u->login, 0, sizeof(u->login)) && u->login[0]);
        CHECK(memchr(u->password, 0, sizeof(u->password)) && u->password[0]);
        CHECK(memchr(u->name, 0, sizeof(u->name)) && u->name[0]);
    }
    for (int i = 0; i < s->config.max_players; ++i) {
        Session *session = &s->sessions[i];
        if (!session->user) {
            CHECK(!session->room && !session->connection);
            continue;
        }
        CHECK(in_table(session->user, s->users, s->user_capacity, sizeof(User)));
        CHECK(session->user->used && session->user->registration_expires == 0);
        for (int j = i + 1; j < s->config.max_players; ++j)
            CHECK(s->sessions[j].user != session->user);
        if (session->state == SESSION_ONLINE) {
            CHECK(session_online(session));
            bool found = false;
            for (size_t j = 0; j < s->connection_capacity; ++j)
                if (s->connections[j] == session->connection) found = true;
            CHECK(found);
        } else {
            CHECK(session->state == SESSION_SHORT_LOSS || session->state == SESSION_LONG_LOSS);
            CHECK(!session->connection && !session_online(session));
        }
        if (session->room) {
            CHECK(in_table(session->room, s->rooms, (size_t)s->config.lobby_count, sizeof(Room)));
            CHECK((session->room->players[0] == session) != (session->room->players[1] == session));
        }
    }
    for (size_t i = 0; i < s->connection_capacity; ++i) {
        Connection *c = s->connections[i];
        if (!c) continue;
        CHECK(!c->remove && c->fd >= 0);
        CHECK(c->sent <= c->output_size && c->output_size <= CONNECTION_OUTPUT_LIMIT);
        CHECK(c->output_capacity <= CONNECTION_OUTPUT_LIMIT && c->input_capacity <= CONNECTION_INPUT_LIMIT);
        if (c->session) {
            CHECK(in_table(c->session, s->sessions, (size_t)s->config.max_players, sizeof(Session)));
            CHECK(c->session->connection == c && c->session->state == SESSION_ONLINE);
        }
    }
    for (int i = 0; i < s->config.lobby_count; ++i) {
        Room *room = &s->rooms[i];
        CHECK(room->index == i);
        CHECK(room->players[0] || !room->players[1]);
        for (int j = 0; j < 2; ++j) {
            Session *session = room->players[j];
            if (!session) { CHECK(!room->ready[j]); continue; }
            CHECK(in_table(session, s->sessions, (size_t)s->config.max_players, sizeof(Session)));
            CHECK(session->user && session->room == room);
            CHECK(room->players[1 - j] != session);
        }
        if (room->game.active) {
            CHECK(room->players[0] && room->players[1]);
            CHECK(!room->ready[0] && !room->ready[1]);
            CHECK(room->game.paused == (!session_online(room->players[0]) || !session_online(room->players[1])));
            unsigned crosses = 0, noughts = 0;
            for (int row = 0; row < GAME_BOARD_SIZE; ++row)
                for (int col = 0; col < GAME_BOARD_SIZE; ++col) {
                    char cell = room->game.board[row][col];
                    CHECK(cell == ' ' || cell == 'X' || cell == 'O');
                    crosses += cell == 'X';
                    noughts += cell == 'O';
                }
            CHECK(crosses == noughts || crosses == noughts + 1);
            CHECK(room->game.turn == (crosses == noughts ? 'X' : 'O'));
        } else CHECK(!room->game.paused);
    }
}

static void settle(void) {
    drain();
    for (int p = 0; p < PEERS && (size_t)p < h.s.connection_capacity; ++p) {
        Connection *c = client(p);
        if (c && (c->remove || c->read_closed)) drop_peer(p);
    }
    server_tick(&h.s);
    drain();
    invariants();
}

/* Only event-loop bookkeeping is reproduced here. Parsing and all business
 * transitions use public production entry points. Three errors are cumulative;
 * a successful request does not reset them. No fake output_size/sent resets. */
static void request_n(int p, int opcode, const char *payload, size_t size, const char *expected) {
    Connection *c = client(p);
    CHECK(c && !c->remove && !c->read_closed);
    clear_wire();
    trace("step=%u now=%.6f peer=%d op=%d len=%zu text=%.100s expected=%s", step,
          h.s.now, p, opcode, size, payload, expected ? expected : "OK");
    const char *error = command_process(&h.s, c, opcode, payload, size);
    ++totals.commands;
    if ((error == NULL) != (expected == NULL) || (error && strcmp(error, expected))) {
        trace("actual=%s", error ? error : "OK");
        CHECK(false);
    }
    if (error) {
        server_reply(&h.s, c, opcode, false, error);
        if (++c->invalid_messages == 3) c->read_closed = true;
    } else if (c->session) c->session->last_seen = h.s.now;
    settle();
    if (error) {
        char reply[128];
        snprintf(reply, sizeof(reply), "0;%s", error);
        CHECK(event(p, opcode, reply));
    }
}

static void request(int p, int opcode, const char *payload, const char *expected) {
    request_n(p, opcode, payload, strlen(payload), expected);
}

static void advance(double delta) {
    CHECK(delta >= 0);
    clear_wire();
    h.s.now += delta;
    trace("advance %.6f -> %.6f", delta, h.s.now);
    server_timeouts(&h.s);
    settle();
}

static void signup(int p, const char *login) {
    char payload[256];
    open_peer(p);
    snprintf(payload, sizeof(payload), "%s;test-only;%s", login, login);
    request(p, 0, payload, NULL);
    CHECK(event(p, 0, "1;REGISTER_OK"));
    snprintf(payload, sizeof(payload), "%s;test-only", login);
    request(p, 1, payload, NULL);
    CHECK(event(p, 1, "1;LOGIN_OK"));
}

static void start_pair(void) {
    signup(0, "alpha");
    signup(1, "beta");
    request(0, 3, "Lobby1", NULL);
    request(0, 5, "READY", NULL);
    request(1, 3, "Lobby1", NULL);
    request(1, 5, "READY", NULL);
    CHECK(event(0, 5, "START;X") && event(1, 5, "START;O"));
}

static void queued_list_replies(void) {
    begin("list-replies-survive-snapshot-replacement", 2, 1);
    signup(0, "alpha");
    signup(1, "beta");
    clear_wire();
    server_send_menu(&h.s, client(0), true);
    for (int i = 0; i < 3; ++i) {
        CHECK(command_process(&h.s, client(0), 2, "", 0) == NULL);
        ++totals.commands;
    }
    CHECK(command_process(&h.s, client(1), 3, "Lobby1", 6) == NULL);
    ++totals.commands;
    h.s.now += 1;
    server_tick(&h.s); /* Replace the old broadcast, retaining every LIST reply. */
    settle();
    const char *old_menu = "1;MENU[LOBBY[0;Lobby1;0/2;0;]]";
    const char *new_menu = "1;MENU[LOBBY[0;Lobby1;1/2;0;beta]]";
    size_t offset = 0;
    for (int i = 0; i < 4; ++i) {
        const char *expected = i < 3 ? old_menu : new_menu;
        size_t length = strlen(expected);
        CHECK(h.peers[0].size - offset >= length + 12);
        CHECK(memcmp(h.peers[0].wire + offset, "HHTTT02", 7) == 0);
        CHECK(memcmp(h.peers[0].wire + offset + 11, expected, length) == 0);
        offset += length + 12;
    }
    CHECK(offset == h.peers[0].size);
    finish();
}

static void pending_disconnect(void) {
    begin("pending-disconnect-contract", 2, 1);
    start_pair();
    /* poll/read/output failures set remove before cleanup calls disconnect.
     * This is an intentional transient, so settled-state invariants run only
     * after observing command_process, not between remove and cleanup. */
    client(1)->remove = true;
    CHECK(!session_online(client(1)->session));
    CHECK(!h.s.rooms[0].game.paused);
    const char *error = command_process(&h.s, client(0), 5, "MOVE;0;0", 8);
    ++totals.commands;
    fprintf(stderr, "pending-disconnect: opponent_online=%d result=%s board[0][0]=%c turn=%c\n",
            session_online(client(1)->session), error ? error : "OK",
            h.s.rooms[0].game.board[0][0], h.s.rooms[0].game.turn);
    bool rejected = error != NULL && h.s.rooms[0].game.board[0][0] == ' ';
    settle();
    finish();
    CHECK(rejected);
}

static User *find_user(const char *login) {
    for (size_t i = 0; i < h.s.user_capacity; ++i)
        if (h.s.users[i].used && strcmp(h.s.users[i].login, login) == 0) return &h.s.users[i];
    return NULL;
}

static size_t user_count(void) {
    size_t n = 0;
    for (size_t i = 0; i < h.s.user_capacity; ++i) n += h.s.users[i].used;
    return n;
}

static void disconnect(int p) {
    clear_wire();
    drop_peer(p);
    settle();
}

static void login(int p, const char *name) {
    char payload[256];
    open_peer(p);
    snprintf(payload, sizeof(payload), "%s;test-only", name);
    request(p, 1, payload, NULL);
    CHECK(event(p, 1, "1;LOGIN_OK"));
}

/* Advance logical time while one chosen survivor sends real PING commands. */
static void advance_alive(double delta, int p) {
    while (delta > 0) {
        double part = delta > 20 ? 20 : delta;
        advance(part);
        request(p, 6, "PING", NULL);
        delta -= part;
    }
}

static void credentials(void) {
    begin("credential-lengths-and-fields", 4, 2);
    const size_t limits[] = {32, 128, 64};
    for (size_t field = 0; field < 3; ++field) {
        for (int extra = -1; extra <= 1; ++extra) {
            char fields[3][132] = {"name", "password", "display"}, payload[400];
            size_t n = (size_t)((int)limits[field] + extra);
            memset(fields[field], (int)('a' + field), n);
            fields[field][n] = 0;
            if (field != 0) snprintf(fields[0], sizeof(fields[0]), "user%zu%d", field, extra + 1);
            snprintf(payload, sizeof(payload), "%s;%s;%s", fields[0], fields[1], fields[2]);
            open_peer(0);
            request(0, 0, payload, extra > 0 ? "INVALID_MESSAGE_FORMAT" : NULL);
            if (extra <= 0) {
                User *u = find_user(fields[0]);
                CHECK(u && strcmp(u->login, fields[0]) == 0);
                CHECK(strcmp(u->password, fields[1]) == 0 && strcmp(u->name, fields[2]) == 0);
            }
            disconnect(0);
        }
    }
    const char *bad[] = {";pw;name", "name;;name", "name;pw;", "name;pw;name;",
        "name;pw;name;x;y", " name;pw;name", "name ;pw;name", "name; pw;name",
        "name;pw ;name", "name;pw; name", "name;pw;name ", "bad[name;pw;name",
        "bad]name;pw;name", "bad,name;pw;name", "name;bad,pw;name", "name;pw;bad[name",
        "name;pw;bad\tname", "name;pw;bad\rname", "name;pw;bad\nname", "name;pw;bad\177name",
        "name;pw;bad\200name", "name;pw", "", "a;b;c;d;e;f"};
    for (size_t i = 0; i < sizeof(bad) / sizeof(bad[0]); ++i) {
        open_peer(0);
        size_t before = user_count();
        request(0, 0, bad[i], "INVALID_MESSAGE_FORMAT");
        CHECK(user_count() == before && !client(0)->registered_account);
        disconnect(0);
    }
    open_peer(0);
    static const char nul[] = "name;pw;na\0me";
    request_n(0, 0, nul, sizeof(nul) - 1, "INVALID_MESSAGE_FORMAT");
    char payload[300], name[33], password[129], display[65];
    memset(name, 'N', 32); name[32] = 0;
    memset(password, 'P', 128); password[128] = 0;
    memset(display, 'D', 64); display[64] = 0;
    snprintf(payload, sizeof(payload), "%s;%s;%s", name, password, display);
    request(0, 0, payload, NULL);
    User *stable = find_user(name);
    request(0, 0, "another;p;n", "REGISTRATION_LIMIT_REACHED");
    snprintf(payload, sizeof(payload), "%s;%s", name, password);
    request(0, 1, payload, NULL);
    CHECK(client(0)->session->user == stable && stable->registration_expires == 0);
    request(0, 1, payload, NULL);
    CHECK(client(0)->invalid_messages == 2);
    open_peer(1);
    request(1, 1, payload, "USER_HAS_ALREADY_LOGGED_IN_VIA_ANOTHER_CLIENT");
    disconnect(1);
    signup(1, "other");
    request(1, 1, payload, "USER_HAS_ALREADY_LOGGED_IN_VIA_ANOTHER_CLIENT");
    CHECK(strcmp(client(1)->session->user->login, "other") == 0);
    request(1, 0, "another;p;n", "USER_ALREADY_LOGGED_IN");
    disconnect(1);
    open_peer(1);
    request(1, 0, "has space;two words;Display Name", NULL);
    request(1, 1, "has space;two words", NULL);
    CHECK(client(1)->session->user->registration_expires == 0);
    finish();
}

static void bad_commands(void) {
    begin("bad-commands-and-cumulative-error-close", 4, 2);
    open_peer(0);
    request(0, 5, "MOVE;0;0", "UNAUTHORIZED");
    request(0, 6, "PING", NULL);
    request(0, 2, "", "UNAUTHORIZED");
    request(0, 6, "ping", "INVALID_PING_FORMAT");
    CHECK(client(0) == NULL);
    signup(0, "alpha");
    struct Bad { int opcode; const char *payload, *error; } cases[] = {
        {99, "", "UNKNOWN_OPCODE"}, {2, ";", "INVALID_MESSAGE_FORMAT"},
        {3, "Lobby999", "LOBBY_NOT_FOUND"}, {3, "abcdefghijklmnopq", "INVALID_MESSAGE_FORMAT"},
        {3, "Lobby1;", "INVALID_MESSAGE_FORMAT"}, {4, "Lobby2", "USER_NOT_IN_LOBBY"},
        {5, "READY;", "INVALID_MESSAGE_FORMAT"}, {5, "READY;x;y;z;w", "INVALID_MESSAGE_FORMAT"},
        {5, "BOGUS;x;y;z;w", "UNKNOWN_GAME_SUBTYPE"}, {5, "", "UNKNOWN_GAME_SUBTYPE"},
        {5, "MOVE;2147483648;0", "INVALID_MESSAGE_FORMAT"},
        {5, "MOVE;-2147483649;0", "INVALID_MESSAGE_FORMAT"},
        {5, "MOVE;2147483647;0", "INVALID_MOVE"}, {5, "MOVE;-2147483648;0", "INVALID_MOVE"},
        {5, "MOVE;0tail;0", "INVALID_MESSAGE_FORMAT"}, {5, "MOVE;0;0;", "INVALID_MESSAGE_FORMAT"},
        {5, "MOVE;+1;0", "INVALID_MESSAGE_FORMAT"}, {5, "MOVE; 1;0", "INVALID_MESSAGE_FORMAT"},
        {5, "MOVE;-1;0", "INVALID_MOVE"}, {5, "MOVE;10;0", "INVALID_MOVE"},
        {5, "MOVE;0;0", "LOBBY_NOT_FOUND"}, {5, "READY", "LOBBY_NOT_FOUND"},
        {1, "alpha;wrong", "INVALID_CREDENTIALS"}, {1, "absent;test-only", "USER_NOT_FOUND"},
        {1, "alpha;test-only;", "INVALID_MESSAGE_FORMAT"}, {6, "PING;", "INVALID_PING_FORMAT"}
    };
    Session *stable = client(0)->session;
    for (size_t i = 0; i < sizeof(cases) / sizeof(cases[0]); ++i) {
        if (!client(0)) login(0, "alpha");
        double seen = stable->last_seen;
        request(0, cases[i].opcode, cases[i].payload, cases[i].error);
        CHECK(stable->last_seen == seen && stable->room == NULL);
    }
    if (!client(0)) login(0, "alpha");
    /* Exactly 12 LISTs at one timestamp; PING does not spend a token. */
    advance(1);
    for (int i = 0; i < 12; ++i) request(0, 2, "", NULL);
    request(0, 6, "PING", NULL);
    request(0, 2, "", "RATE_LIMITED");
    finish();
}

static void recovery_and_capacity(void) {
    begin("ready-pause-recovery-capacity-wrong-turn", 2, 2);
    signup(0, "alpha"); signup(1, "beta");
    Session *a = client(0)->session, *b = client(1)->session;
    request(0, 3, "Lobby1", NULL);
    request(0, 5, "READY", NULL);
    disconnect(0);
    request(1, 3, "Lobby1", NULL);
    request(1, 5, "READY", NULL);
    CHECK(h.s.rooms[0].ready[0] && h.s.rooms[0].ready[1] && !h.s.rooms[0].game.active);
    open_peer(2);
    request(2, 0, "third;test-only;Third", NULL);
    request(2, 1, "third;test-only", "SERVER_FULL");
    login(0, "alpha");
    CHECK(client(0)->session == a && h.s.rooms[0].game.active);
    CHECK(event(0, 5, "START;X"));
    request(1, 5, "MOVE;1;0", "NOT_YOUR_TURN");
    request(0, 5, "MOVE;9;9", NULL);
    CHECK(event(1, 5, "UPDATE;9;9;X") && event(1, 5, "TURN;O"));
    disconnect(1);
    request(0, 5, "MOVE;0;0", "GAME_NOT_STARTED");
    CHECK(h.s.rooms[0].game.board[0][0] == ' ' && h.s.rooms[0].game.turn == 'O');
    login(1, "beta");
    CHECK(client(1)->session == b);
    CHECK(event(1, 5, "STATE;0;Lobby1;0;alpha;0;ONLINE;ACTIVE"));
    CHECK(event(1, 5, "RESTORE;O") && event(1, 5, "UPDATE;9;9;X") && event(1, 5, "TURN;O"));
    CHECK(event(0, 5, "1;OPP_BACK"));
    request(1, 5, "MOVE;9;9", "INVALID_MOVE");
    request(1, 5, "MOVE;9;8", NULL);
    request(0, 5, "MOVE;0;0", NULL);
    disconnect(0); disconnect(1);
    login(1, "beta");
    CHECK(h.s.rooms[0].game.paused);
    CHECK(event(1, 5, "STATE;0;Lobby1;0;alpha;0;SHORT_LOSS;PAUSED"));
    request(1, 5, "MOVE;1;0", "GAME_NOT_STARTED");
    login(0, "alpha");
    CHECK(!h.s.rooms[0].game.paused && client(0)->session == a);
    request(1, 5, "MOVE;1;0", NULL);
    request(0, 4, "Lobby1", NULL);
    CHECK(event(1, 5, "END;WIN;O"));
    CHECK(!a->room && !b->room);
    finish();
}

static void lifetime_edges(void) {
    const double epsilon = 1.0 / 1024;
    begin("keepalive-long-loss-final-120-boundaries", 2, 1);
    start_pair();
    Session *a = client(0)->session, *b = client(1)->session;
    advance(30 - epsilon);
    CHECK(a->state == SESSION_ONLINE && b->state == SESSION_ONLINE);
    request(1, 6, "PING", NULL);
    request(0, 99, "bad", "UNKNOWN_OPCODE");
    advance(epsilon);
    CHECK(client(0) == NULL && a->state == SESSION_SHORT_LOSS);
    CHECK(a->disconnected_at == 1054 && h.s.rooms[0].game.paused);
    CHECK(event(1, 5, "1;OPP_SHORT_LOSS"));
    advance_alive(60 - epsilon, 1);
    CHECK(a->state == SESSION_SHORT_LOSS);
    advance(epsilon);
    CHECK(a->state == SESSION_LONG_LOSS && event(1, 5, "RESULT;WIN;O;DISCONNECTED"));
    CHECK(event(1, 5, "STATE;-1;GENERAL;0;;0;NONE;WAITING"));
    advance_alive(60 - epsilon, 1);
    CHECK(a->user && !a->room && a->state == SESSION_LONG_LOSS);
    /* Retained identity can reconnect, but the expired match cannot resume. */
    login(0, "alpha");
    CHECK(client(0)->session == a && !h.s.rooms[0].game.active);
    CHECK(event(0, 5, "RESULT;WIN;O;DISCONNECTED"));
    disconnect(0);
    advance_alive(120 - epsilon, 1);
    CHECK(a->user != NULL);
    advance(epsilon);
    CHECK(!a->user && !a->room && !a->connection && !b->room);
    User *account = find_user("alpha");
    CHECK(account && account->registration_expires == 0);
    login(0, "alpha");
    CHECK(client(0)->session == a && a->user == account && a->room == NULL);
    CHECK(event(0, 5, "STATE;-1;GENERAL;0;;0;NONE;WAITING"));
    finish();

    begin("both-offline-staggered-final-expiry", 2, 1);
    start_pair();
    a = client(0)->session; b = client(1)->session;
    disconnect(0);
    advance_alive(10, 1);
    disconnect(1);
    advance(110);
    CHECK(!a->user && b->user && b->room == NULL);
    CHECK(b->state == SESSION_LONG_LOSS && !h.s.rooms[0].game.active);
    advance(10);
    CHECK(!b->user && user_count() == 2);
    login(1, "beta");
    CHECK(client(1)->session == a && !client(1)->session->room);
    finish();

    begin("both-offline-simultaneous-final-expiry", 2, 1);
    start_pair();
    a = client(0)->session; b = client(1)->session;
    disconnect(0); disconnect(1);
    advance(120);
    CHECK(!a->user && !b->user && !h.s.rooms[0].players[0] && !h.s.rooms[0].players[1]);
    CHECK(user_count() == 2);
    finish();
}

static void registry(int players) {
    begin(players == 1024 ? "maximum-4096-account-registry" : "minimum-64-account-registry", players, 32);
    signup(0, "permanent");
    User *permanent = client(0)->session->user;
    disconnect(0);
    size_t capacity = h.s.account_capacity;
    for (size_t i = 1; i < capacity; ++i) {
        char payload[128];
        snprintf(payload, sizeof(payload), "pending%zu;test-only;Pending%zu", i, i);
        open_peer(0);
        request(0, 0, payload, NULL);
        disconnect(0);
    }
    CHECK(user_count() == capacity);
    open_peer(0);
    request(0, 0, "overflow;test-only;Overflow", "REGISTRATION_FULL");
    request(0, 0, "permanent;test-only;Duplicate", "USER_ALREADY_EXISTS");
    request(0, 1, "permanent;test-only", NULL);
    CHECK(client(0)->session->user == permanent);
    User *reused = find_user("pending1");
    CHECK(reused != NULL);
    open_peer(1);
    advance(30 - 1.0 / 1024);
    request(0, 6, "PING", NULL);
    request(1, 1, "pending1;wrong", "INVALID_CREDENTIALS");
    request(1, 6, "PING", NULL);
    CHECK(user_count() == capacity && reused->registration_expires == 1054);
    advance(1.0 / 1024);
    CHECK(user_count() == 1 && permanent->used && !reused->used);
    request(1, 1, "pending1;test-only", "USER_NOT_FOUND");
    request(1, 0, "replacement;test-only;Replacement", NULL);
    CHECK(find_user("replacement") == reused);
    request(1, 1, "replacement;test-only", NULL);
    CHECK(reused->registration_expires == 0);
    CHECK(client(0)->session->user == permanent);
    finish();

    if (players != 2) return;
    begin("pending-account-login-other-transport-and-exact-deadline", 2, 1);
    open_peer(0);
    request(0, 0, "lost;test-only;Lost", NULL);
    User *slot = find_user("lost");
    disconnect(0);
    advance(29);
    login(0, "lost");
    CHECK(client(0)->session->user == slot && slot->registration_expires == 0);
    open_peer(1);
    request(1, 0, "unclaimed;test-only;Unclaimed", NULL);
    advance(30);
    CHECK(slot->used && !find_user("unclaimed"));
    request(1, 1, "unclaimed;test-only", "USER_NOT_FOUND");
    request(1, 0, "new;test-only;New", "REGISTRATION_LIMIT_REACHED");
    finish();
}

static void join_pair(void) {
    advance(1); /* Refill lobby tokens between games. */
    request(0, 3, "Lobby1", NULL); request(1, 3, "Lobby1", NULL);
    request(0, 5, "READY", NULL); request(1, 5, "READY", NULL);
}

static void play(int peer, int row, int col) {
    char payload[64];
    snprintf(payload, sizeof(payload), "MOVE;%d;%d", row, col);
    request(peer, 5, payload, NULL);
    ++totals.moves;
    CHECK(event(peer, 5, "1;MOVE_OK"));
}

static void completed_games(void) {
    begin("win-draw-leave-reset-sequences", 4, 2);
    start_pair();
    for (int i = 0; i < 4; ++i) { play(0, 0, i); play(1, 1, i); }
    play(0, 0, 4);
    CHECK(event(0, 5, "END;WIN;X") && event(1, 5, "END;WIN;X"));
    CHECK(!client(0)->session->room && !client(1)->session->room);
    join_pair();
    for (int i = 0; i < 5; ++i) { play(0, 9, i * 2); play(1, i, 0); }
    CHECK(event(0, 5, "END;WIN;O") && event(1, 5, "END;WIN;O"));
    join_pair();
    int positions[2][50], used[2] = {0, 0};
    for (int row = 0; row < 10; ++row)
        for (int col = 0; col < 10; ++col) {
            int player = ((row + 2 * col) % 4 >= 2);
            CHECK(used[player] < 50);
            positions[player][used[player]++] = row * 10 + col;
        }
    CHECK(used[0] == 50 && used[1] == 50);
    for (int i = 0; i < 50; ++i)
        for (int p = 0; p < 2; ++p) play(p, positions[p][i] / 10, positions[p][i] % 10);
    CHECK(event(0, 5, "END;DRAW") && event(1, 5, "END;DRAW"));
    CHECK(!h.s.rooms[0].game.active && !h.s.rooms[0].ready[0] && !h.s.rooms[0].ready[1]);
    join_pair();
    request(0, 4, "Lobby1", NULL);
    CHECK(event(1, 5, "1;OPP_DISCONNECTED") && event(1, 5, "END;WIN;O"));
    advance(1);
    request(0, 3, "Lobby1", NULL); request(1, 3, "Lobby1", NULL);
    request(1, 5, "READY", NULL);
    request(0, 4, "Lobby1", NULL);
    /* Only the leaver returns to GENERAL. The waiting player keeps its readiness
     * and moves to the first seat, so it plays X in the next game. */
    CHECK(!client(0)->session->room);
    CHECK(h.s.rooms[0].players[0] == client(1)->session && !h.s.rooms[0].players[1]);
    CHECK(h.s.rooms[0].ready[0] && !h.s.rooms[0].ready[1]);
    CHECK(event(0, 5, "STATE;-1;GENERAL;0;;0;NONE;WAITING"));
    CHECK(event(1, 5, "STATE;0;Lobby1;1;;0;NONE;WAITING"));
    request(0, 3, "Lobby1", NULL);
    request(0, 5, "READY", NULL);
    CHECK(event(1, 5, "START;X") && event(0, 5, "START;O"));
    finish();
}

static void waiting_room_keeps_remaining_player(void) {
    begin("waiting-room-expiry-keeps-the-other-player", 2, 1);
    signup(0, "alpha");
    signup(1, "beta");
    request(0, 3, "Lobby1", NULL);
    request(1, 3, "Lobby1", NULL);
    Session *beta = client(1)->session;
    disconnect(0);
    CHECK(beta->room == &h.s.rooms[0]);
    advance_alive(100, 1);
    advance(20); /* alpha's retained session expires after 120 seconds */
    CHECK(beta->room == &h.s.rooms[0]);
    CHECK(h.s.rooms[0].players[0] == beta && !h.s.rooms[0].players[1]);
    CHECK(event(1, 5, "1;OPP_DISCONNECTED"));
    CHECK(event(1, 5, "STATE;0;Lobby1;0;;0;NONE;WAITING"));
    finish();
}

static void forfeit_reaches_offline_opponent(void) {
    begin("leave-during-pause-keeps-forfeit-for-offline-opponent", 2, 1);
    start_pair();
    Session *beta = client(1)->session;
    disconnect(1);
    CHECK(h.s.rooms[0].game.paused);
    request(0, 4, "Lobby1", NULL);
    CHECK(!h.s.rooms[0].game.active && !beta->room);
    login(1, "beta");
    /* The player who did not give up must still learn how the match ended. */
    CHECK(event(1, 5, "END;WIN;O"));
    CHECK(event(1, 5, "STATE;-1;GENERAL;0;;0;NONE;WAITING"));
    finish();
}

static void accounts_never_block_guests(void) {
    begin("full-account-registry-still-admits-guests", 2, 1);
    for (int i = 0; i < 64; ++i) { /* max(64, 4 * max_players) accounts */
        char payload[128];
        snprintf(payload, sizeof(payload), "account%d;test-only;Account%d", i, i);
        open_peer(0);
        request(0, 0, payload, NULL);
        disconnect(0);
    }
    open_peer(0);
    request(0, 0, "overflow;test-only;Overflow", "REGISTRATION_FULL");
    open_peer(1);
    request(1, 7, "visitor;cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc", NULL);
    CHECK(event(1, 7, "1;GUEST_OK"));
    finish();
}

static void output_limit(void) {
    begin("controlled-output-cap-disconnect-and-recovery", 2, 1);
    start_pair();
    Connection *c = client(0);
    Session *stable = c->session;
    unsigned sent = 0;
    /* Deliberate exception to draining: simulate a real nonreading client,
     * then run the normal disconnect lifecycle as soon as remove is set. */
    while (!c->remove && sent < CONNECTION_OUTPUT_LIMIT) {
        CHECK(command_process(&h.s, c, 6, "PING", 4) == NULL);
        ++sent; ++totals.commands;
    }
    CHECK(c->remove && sent < CONNECTION_OUTPUT_LIMIT);
    CHECK(connection_pending(c) <= CONNECTION_OUTPUT_LIMIT && c->output_capacity <= CONNECTION_OUTPUT_LIMIT);
    clear_wire(); settle();
    CHECK(!client(0) && stable->connection == NULL && h.s.rooms[0].game.paused);
    CHECK(event(1, 5, "1;OPP_SHORT_LOSS"));
    login(0, "alpha");
    CHECK(client(0)->session == stable && !h.s.rooms[0].game.paused);
    play(0, 0, 0);
    finish();
}

/* The reference uses account IDs and a flat board, never production state to
 * decide an outcome. Addresses are recorded only to check stable slot identity.
 * Accounts are claimed up front; pending registrations have directed coverage. */
typedef struct {
    int state; /* 0 absent, 1 online, 2 short loss, 3 long loss */
    int peer, room;
    double seen, lost;
    User *user_address;
    Session *session_address;
} RefAccount;
typedef struct {
    int players[2];
    bool ready[2], active;
    char board[100], turn;
    double turn_left;
} RefRoom;
static struct {
    RefAccount accounts[ACCOUNTS];
    RefRoom rooms[ROOMS];
    int auth[PEERS];
    unsigned errors[PEERS];
    double credits[PEERS], rate_at[PEERS];
} model;

static void ref_clear_room(int room) {
    RefRoom *r = &model.rooms[room];
    for (int i = 0; i < 2; ++i)
        if (r->players[i] >= 0) model.accounts[r->players[i]].room = -1;
    *r = (RefRoom){.players = {-1, -1}};
}

/* Leaving (or expiring from) a room: a match ends for both players, while a
 * waiting room keeps the other player, moved to the first seat with its readiness. */
static void ref_leave(int room, int id) {
    RefRoom *r = &model.rooms[room];
    if (r->active) {
        ref_clear_room(room);
        return;
    }
    model.accounts[id].room = -1;
    if (r->players[0] == id) {
        r->players[0] = r->players[1];
        r->ready[0] = r->ready[1];
    }
    r->players[1] = -1;
    r->ready[1] = false;
}

static bool ref_online(int id) {
    return id >= 0 && model.accounts[id].state == 1;
}

static bool ref_paused(const RefRoom *r) {
    return r->active && (!ref_online(r->players[0]) || !ref_online(r->players[1]));
}

static void ref_loss(int p) {
    int id = model.auth[p];
    if (id >= 0) {
        RefAccount *a = &model.accounts[id];
        CHECK(a->state == 1 && a->peer == p);
        a->state = 2;
        a->lost = h.s.now;
        a->peer = -1;
        model.auth[p] = -1;
    }
}

static void ref_tick(void) {
    for (int i = 0; i < ROOMS; ++i) {
        RefRoom *r = &model.rooms[i];
        if (!r->active && r->ready[0] && r->ready[1] &&
            ref_online(r->players[0]) && ref_online(r->players[1])) {
            r->active = true;
            r->ready[0] = r->ready[1] = false;
            memset(r->board, ' ', sizeof(r->board));
            r->turn = 'X';
            r->turn_left = 60;
        }
    }
}

static void ref_check(void) {
    int retained = 0;
    CHECK(user_count() == ACCOUNTS);
    for (int i = 0; i < ACCOUNTS; ++i) {
        RefAccount *a = &model.accounts[i];
        char name[32];
        snprintf(name, sizeof(name), "random%d", i);
        CHECK(find_user(name) == a->user_address);
        Session *actual = NULL;
        for (int j = 0; j < h.s.config.max_players; ++j)
            if (h.s.sessions[j].user == a->user_address) actual = &h.s.sessions[j];
        if (!a->state) { CHECK(actual == NULL && a->session_address == NULL); continue; }
        ++retained;
        CHECK(actual && actual == a->session_address);
        CHECK(actual->state == (a->state == 1 ? SESSION_ONLINE :
                               a->state == 2 ? SESSION_SHORT_LOSS : SESSION_LONG_LOSS));
        CHECK(actual->last_seen == a->seen);
        CHECK(actual->disconnected_at == a->lost);
        CHECK(actual->room == (a->room < 0 ? NULL : &h.s.rooms[a->room]));
        if (a->state == 1) {
            CHECK(client(a->peer) && client(a->peer)->session == actual);
            CHECK(actual->connection == client(a->peer));
        } else CHECK(!actual->connection);
    }
    CHECK(retained <= h.s.config.max_players);
    for (int p = 0; p < PEERS; ++p) {
        Connection *c = client(p);
        CHECK((c && c->session) == (model.auth[p] >= 0));
        if (c) CHECK(c->invalid_messages == model.errors[p]);
    }
    for (int i = 0; i < ROOMS; ++i) {
        RefRoom *r = &model.rooms[i];
        Room *actual = &h.s.rooms[i];
        for (int j = 0; j < 2; ++j) {
            CHECK(actual->players[j] == (r->players[j] < 0 ? NULL : model.accounts[r->players[j]].session_address));
            CHECK(actual->ready[j] == r->ready[j]);
        }
        CHECK(actual->game.active == r->active && actual->game.paused == ref_paused(r));
        if (r->active) {
            CHECK(actual->game.turn == r->turn);
            CHECK(memcmp(actual->game.board, r->board, sizeof(r->board)) == 0);
        }
    }
}

/* Five-window evaluation is deliberately different from game_has_won's run
 * traversal. It also makes the sequential model independent of game.c. */
static bool ref_win(const char board[100], char mark) {
    const int dr[] = {0, 1, 1, 1}, dc[] = {1, 0, 1, -1};
    for (int row = 0; row < 10; ++row)
        for (int col = 0; col < 10; ++col)
            for (int d = 0; d < 4; ++d) {
                int end_row = row + 4 * dr[d], end_col = col + 4 * dc[d];
                if (end_row > 9 || end_col < 0 || end_col > 9) continue;
                bool match = true;
                for (int n = 0; n < 5; ++n)
                    if (board[(row + n * dr[d]) * 10 + col + n * dc[d]] != mark) match = false;
                if (match) return true;
            }
    return false;
}

static void ref_open(int p) {
    open_peer(p);
    model.auth[p] = -1;
    model.errors[p] = 0;
    model.credits[p] = 12;
    model.rate_at[p] = h.s.now;
}

/* Generated requests are deliberately typed. This is not a second parser:
 * malformed bytes and field boundaries are tested with explicit tables above. */
static void ref_command(int p, int opcode, int target, int row, int col) {
    int id = model.auth[p];
    RefAccount *a = id < 0 ? NULL : &model.accounts[id];
    char payload[128] = "", response[128] = "";
    const char *error = NULL;
    bool ready_command = opcode == 5 && target == 0;
    bool login_bad_password = opcode == 1 && row != 0;
    bool login_restore = false;
    if (opcode >= 2 && opcode <= 4) {
        double replenished = model.credits[p] + 12 * (h.s.now - model.rate_at[p]);
        model.credits[p] = replenished < 12 ? replenished : 12;
        model.rate_at[p] = h.s.now;
        if (model.credits[p] < 1) error = "RATE_LIMITED";
        else model.credits[p] -= 1;
    }
    if (opcode == 1) {
        snprintf(payload, sizeof(payload), "random%d;%s", target, login_bad_password ? "wrong" : "test-only");
        RefAccount *wanted = &model.accounts[target];
        if (login_bad_password) error = "INVALID_CREDENTIALS";
        else if (id >= 0 && id != target) error = "USER_HAS_ALREADY_LOGGED_IN_VIA_ANOTHER_CLIENT";
        else if (id != target && wanted->state == 1) error = "USER_HAS_ALREADY_LOGGED_IN_VIA_ANOTHER_CLIENT";
        else if (id != target) {
            int occupied = 0;
            for (int i = 0; i < ACCOUNTS; ++i) occupied += model.accounts[i].state != 0;
            if (!wanted->state && occupied == h.s.config.max_players) error = "SERVER_FULL";
            else {
                login_restore = wanted->state != 0 && wanted->room >= 0 && model.rooms[wanted->room].active;
                if (wanted->state) ++totals.reconnects;
                wanted->state = 1; wanted->peer = p; wanted->lost = 0;
                model.auth[p] = target;
            }
        }
        strcpy(response, "1;LOGIN_OK");
    } else if (opcode == 2) {
        if (!error && !a) error = "UNAUTHORIZED";
    } else if (opcode == 3 || opcode == 4) {
        snprintf(payload, sizeof(payload), "Lobby%d", target + 1);
        if (!error && !a) error = "UNAUTHORIZED";
        if (!error && target >= ROOMS) error = "LOBBY_NOT_FOUND";
        if (!error) {
            RefRoom *r = &model.rooms[target];
            if (opcode == 3) {
                if (a->room >= 0) error = "YOU_ARE_ALREADY_IN_ANOTHER_LOBBY";
                else if (r->players[0] >= 0 && r->players[1] >= 0) error = "LOBBY_IS_FULL";
                else {
                    int slot = r->players[0] >= 0;
                    r->players[slot] = id;
                    a->room = target;
                }
                strcpy(response, "1;JOIN_OK");
            } else {
                if (a->room != target) error = "USER_NOT_IN_LOBBY";
                else ref_leave(target, id);
                strcpy(response, "1;LEAVE_OK");
            }
        }
    } else if (opcode == 5) {
        if (ready_command) strcpy(payload, "READY");
        else snprintf(payload, sizeof(payload), "MOVE;%d;%d", row, col);
        if (!a) error = "UNAUTHORIZED";
        else if (!ready_command && (row < 0 || row > 9 || col < 0 || col > 9)) error = "INVALID_MOVE";
        else if (a->room < 0) error = "LOBBY_NOT_FOUND";
        else {
            RefRoom *r = &model.rooms[a->room];
            int slot = r->players[0] == id ? 0 : 1;
            if (ready_command) {
                if (r->active) error = "GAME_ALREADY_STARTED";
                else r->ready[slot] = true;
                strcpy(response, "1;READY_OK");
            } else {
                char mark = slot == 0 ? 'X' : 'O';
                if (!r->active || ref_paused(r)) error = "GAME_NOT_STARTED";
                else if (r->turn != mark) error = "NOT_YOUR_TURN";
                else if (r->board[row * 10 + col] != ' ') error = "INVALID_MOVE";
                else {
                    r->board[row * 10 + col] = mark;
                    ++totals.moves;
                    if (ref_win(r->board, mark) || memchr(r->board, ' ', 100) == NULL) ref_clear_room(a->room);
                    else { r->turn = mark == 'X' ? 'O' : 'X'; r->turn_left = 60; }
                }
                strcpy(response, "1;MOVE_OK");
            }
        }
    } else if (opcode == 6) {
        strcpy(payload, "PING"); strcpy(response, "1;PONG");
    } else error = "UNKNOWN_OPCODE";

    if (error) {
        if (++model.errors[p] == 3) ref_loss(p);
    } else if (model.auth[p] >= 0) model.accounts[model.auth[p]].seen = h.s.now;
    ref_tick();
    request(p, opcode, payload, error);
    if (!error && response[0]) CHECK(event(p, opcode, response));
    if (opcode == 1 && !error) {
        RefAccount *wanted = &model.accounts[target];
        if (!wanted->session_address) wanted->session_address = client(p)->session;
        if (login_restore) {
            RefRoom *r = &model.rooms[wanted->room];
            char restore[16];
            snprintf(restore, sizeof(restore), "RESTORE;%c", r->players[0] == target ? 'X' : 'O');
            CHECK(event(p, 5, restore));
            for (int n = 0; n < 100; ++n) {
                if (r->board[n] == ' ') continue;
                char update[64];
                snprintf(update, sizeof(update), "UPDATE;%d;%d;%c", n / 10, n % 10, r->board[n]);
                CHECK(event(p, 5, update));
            }
            snprintf(restore, sizeof(restore), "TURN;%c", r->turn);
            CHECK(event(p, 5, restore));
        }
    }
    ref_check();
}

static void ref_advance(double delta) {
    double now = h.s.now + delta;
    for (int i = 0; i < ROOMS; ++i) {
        RefRoom *r = &model.rooms[i];
        if (!r->active) continue;
        if (!ref_paused(r)) {
            r->turn_left -= delta;
            if (r->turn_left <= 0) ref_clear_room(i);
        } else {
            for (int j = 0; j < 2; ++j) {
                int id = r->players[j];
                if (id >= 0 && !ref_online(id) && now - model.accounts[id].lost >= 60) {
                    ref_clear_room(i);
                    break;
                }
            }
        }
    }
    for (int i = 0; i < ACCOUNTS; ++i) {
        RefAccount *a = &model.accounts[i];
        if (a->state == 1) {
            if (now - a->seen >= 30) {
                model.auth[a->peer] = -1;
                a->state = 2; a->peer = -1; a->lost = now;
            }
        } else if (a->state && now - a->lost >= 120) {
            if (a->room >= 0) ref_leave(a->room, i);
            a->state = 0; a->session_address = NULL;
        } else if (a->state == 2 && now - a->lost >= 60) a->state = 3;
    }
    ref_tick();
    advance(delta);
    ref_check();
}

static void randomized(uint32_t initial_seed, unsigned steps) {
    seed = initial_seed;
    random_state = initial_seed;
    step = 0;
    begin("random-reference-state-machine", 6, ROOMS);
    memset(&model, 0, sizeof(model));
    for (int p = 0; p < PEERS; ++p) model.auth[p] = -1;
    for (int r = 0; r < ROOMS; ++r) ref_clear_room(r);
    for (int i = 0; i < ACCOUNTS; ++i) {
        char name[32];
        snprintf(name, sizeof(name), "random%d", i);
        signup(0, name);
        model.accounts[i] = (RefAccount){.peer = -1, .room = -1,
            .user_address = client(0)->session->user};
        disconnect(0);
        advance(120);
    }
    ref_check();
    uint64_t before = totals.commands, moves_before = totals.moves, reconnect_before = totals.reconnects;
    for (step = 0; step < steps; ++step) {
        int p = (int)(rng() % 12), choice = (int)(rng() % 100);
        if (choice < 5) {
            static const double jumps[] = {0, 0.125, 0.25, 0.5, 1, 1, 1, 2, 5, 10,
                29.9990234375, 30, 59.9990234375, 60, 119.9990234375, 120, 121};
            ref_advance(jumps[rng() % (sizeof(jumps) / sizeof(jumps[0]))]);
            continue;
        }
        if (choice < 9 && client(p)) {
            ref_loss(p); ref_tick(); disconnect(p); ref_check(); continue;
        }
        if (!client(p)) ref_open(p);
        int id = model.auth[p];
        if (id < 0) {
            int target = (int)(rng() % ACCOUNTS);
            /* Prefer meaningful recovery/new login, retaining duplicate/full
             * attempts on one quarter of decisions. */
            if (choice % 4 != 0)
                for (int j = 0; j < ACCOUNTS; ++j) {
                    int candidate = (target + j) % ACCOUNTS;
                    if (model.accounts[candidate].state != 1) { target = candidate; break; }
                }
            ref_command(p, 1, target, choice == 99, 0);
            continue;
        }
        RefAccount *a = &model.accounts[id];
        if (choice > 95) { ref_command(p, 1, (int)(rng() % ACCOUNTS), 0, 0); continue; }
        if (choice > 90) { ref_command(p, 2, 0, 0, 0); continue; }
        if (a->room < 0) {
            int target = (int)(rng() % ROOMS);
            if (choice % 3 != 0)
                for (int j = 0; j < ROOMS; ++j) {
                    int candidate = (target + j) % ROOMS;
                    if (model.rooms[candidate].players[1] < 0) { target = candidate; break; }
                }
            ref_command(p, 3, choice == 90 ? ROOMS : target, 0, 0);
        } else if (choice > 86) ref_command(p, 4, a->room, 0, 0);
        else if (!model.rooms[a->room].active) ref_command(p, 5, 0, 0, 0);
        else if (choice > 80) ref_command(p, 6, 0, 0, 0);
        else {
            RefRoom *r = &model.rooms[a->room];
            if (!ref_paused(r) && choice % 4 != 0) {
                int current = r->players[r->turn == 'O'];
                p = model.accounts[current].peer;
            }
            int cell = (int)(rng() % 100);
            if (choice % 5 != 0)
                for (int j = 0; j < 100; ++j) {
                    int candidate = (cell + j) % 100;
                    if (r->board[candidate] == ' ') { cell = candidate; break; }
                }
            ref_command(p, 5, 1, choice == 80 ? 10 : cell / 10, cell % 10);
        }
    }
    /* Expire every retained session without relying on surviving transports. */
    ref_advance(30);
    ref_advance(120);
    for (int i = 0; i < ACCOUNTS; ++i) CHECK(model.accounts[i].state == 0);
    printf("PASS random seed=%" PRIu32 " steps=%u commands=%" PRIu64 " moves=%" PRIu64 " reconnects=%" PRIu64 "\n",
           seed, steps, totals.commands - before, totals.moves - moves_before, totals.reconnects - reconnect_before);
    finish();
}

#ifdef STATE_STRESS_CALLOC
static size_t allocation_fail_at, allocation_calls, allocation_bytes;
void *__real_calloc(size_t count, size_t size);
void *__wrap_calloc(size_t count, size_t size) {
    if (allocation_fail_at) {
        ++allocation_calls;
        CHECK(size == 0 || count <= SIZE_MAX / size);
        allocation_bytes += count * size;
        if (allocation_calls == allocation_fail_at) return NULL;
    }
    return __real_calloc(count, size);
}

static void allocation_failures(void) {
    case_name = "server-init-calloc-failures";
    history_count = 0;
    Config config = {.port = 5000, .max_players = 1024, .lobby_count = 32};
    size_t expected_bytes = (4096 + 1024) * sizeof(User) + 1024 * sizeof(Session) +
        32 * sizeof(Room) + 2064 * sizeof(Connection *);
    for (size_t i = 1; i <= 4; ++i) {
        Server s;
        memset(&s, 0xa5, sizeof(s));
        allocation_fail_at = i; allocation_calls = 0; allocation_bytes = 0;
        bool result = server_init(&s, &config);
        allocation_fail_at = 0;
        CHECK(!result && allocation_calls == 4 && allocation_bytes == expected_bytes);
        CHECK(!s.users && !s.sessions && !s.rooms && !s.connections);
        CHECK(s.user_capacity == 0 && s.connection_capacity == 0);
        server_destroy(&s);
    }
    ++totals.cases;
    printf("PASS init-calloc failure-points=4 requested-bytes=%zu\n", expected_bytes);
}
#endif

static uint32_t argument(const char *text) {
    char *end;
    errno = 0;
    unsigned long n = strtoul(text, &end, 0);
    CHECK(errno == 0 && end != text && *end == 0 && n > 0 && n <= UINT32_MAX);
    return (uint32_t)n;
}

static void guest_sessions(void) {
    const char *alpha = "alpha;aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
    const char *beta = "beta;bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";
    begin("guest-identity-recovery-and-expiry", 2, 1);
    open_peer(0);
    request(0, 7, alpha, NULL);
    CHECK(event(0, 7, "1;GUEST_OK"));
    request(0, 7, alpha, NULL); /* A repeated request is idempotent. */
    CHECK(user_count() == 1);
    open_peer(1);
    request(1, 7, beta, NULL);
    open_peer(2);
    request(2, 7, "alpha;bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", "NAME_IN_USE");
    request(2, 7, alpha, "SESSION_IN_USE");
    request(2, 7, "third;cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc", "SERVER_FULL");
    CHECK(user_count() == 2); /* Rejected admission must not reserve a name. */
    request(0, 3, "Lobby1", NULL);
    request(1, 3, "Lobby1", NULL);
    request(0, 5, "READY", NULL);
    request(1, 5, "READY", NULL);
    request(0, 5, "MOVE;9;9", NULL);
    drop_peer(0); /* Also models losing the handshake reply before receiving it. */
    open_peer(0);
    request(0, 7, alpha, NULL); /* Recovery works at full capacity. */
    CHECK(event(0, 5, "RESTORE;X") && event(0, 5, "UPDATE;9;9;X"));
    CHECK(event(0, 5, "TURN;O") && !h.s.rooms[0].game.paused);
    request(0, 7, beta, "SESSION_IN_USE"); /* No identity switching. */
    drop_peer(0);
    drop_peer(1);
    advance(120);
    CHECK(user_count() == 0 && !h.s.rooms[0].players[0]);
    /* More joins than the old account cap, with no permanent account buildup. */
    for (int i = 0; i < 70; ++i) {
        open_peer(0);
        request(0, 7, alpha, NULL);
        drop_peer(0);
        advance(120);
        CHECK(user_count() == 0);
    }
    open_peer(0);
    request(0, 7, "alpha;short", "INVALID_MESSAGE_FORMAT");
    request(0, 7, "alpha;AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", "INVALID_MESSAGE_FORMAT");
    finish();
}

static void match_timers(void) {
    const double epsilon = 1.0 / 1024;
    begin("turn-limit-despite-pings-and-invalid-move", 2, 1);
    start_pair();
    CHECK(event(0, 5, "TIMER;TURN;X;60000"));
    for (int i = 0; i < 2; ++i) {
        advance(20);
        request(0, 6, "PING", NULL);
        request(1, 6, "PING", NULL);
    }
    advance(20 - epsilon);
    CHECK(h.s.rooms[0].game.active);
    request(1, 5, "MOVE;0;0", "NOT_YOUR_TURN");
    advance(epsilon);
    CHECK(event(0, 5, "RESULT;CANCEL;INACTIVE;X"));
    CHECK(event(1, 5, "RESULT;CANCEL;INACTIVE;X"));
    CHECK(!h.s.rooms[0].game.active && !client(0)->session->room);
    request(0, 3, "Lobby1", NULL);
    CHECK(!h.s.rooms[0].game.active);
    finish();

    begin("move-refresh-and-pause-preserve-remaining", 2, 1);
    start_pair();
    advance(10);
    request(0, 5, "MOVE;0;0", NULL);
    CHECK(event(1, 5, "TIMER;TURN;O;60000"));
    advance(10);
    disconnect(0);
    CHECK(event(1, 5, "TIMER;RECONNECT;X;60000"));
    request(1, 6, "PING", NULL);
    advance_alive(59, 1);
    login(0, "alpha");
    CHECK(h.s.rooms[0].game.active && !h.s.rooms[0].game.paused);
    CHECK(event(0, 5, "TIMER;TURN;O;50000"));
    CHECK(event(1, 5, "TIMER;TURN;O;50000"));
    for (int i = 0; i < 2; ++i) {
        advance(20);
        request(0, 6, "PING", NULL);
        request(1, 6, "PING", NULL);
    }
    advance(10);
    CHECK(event(0, 5, "RESULT;CANCEL;INACTIVE;O"));
    finish();

    begin("reconnect-at-deadline-cannot-revive-match", 2, 1);
    start_pair();
    disconnect(0);
    advance_alive(59, 1);
    h.s.now += 1; /* LOGIN must enforce deadlines before attaching. */
    login(0, "alpha");
    CHECK(event(1, 5, "RESULT;WIN;O;DISCONNECTED"));
    CHECK(event(0, 5, "RESULT;WIN;O;DISCONNECTED"));
    CHECK(!h.s.rooms[0].game.active && !client(0)->session->room);
    finish();

    begin("both-offline-annul-and-deliver-on-reconnect", 2, 1);
    start_pair();
    disconnect(0);
    advance(5);
    disconnect(1);
    advance(55);
    CHECK(!h.s.rooms[0].game.active);
    login(0, "alpha");
    CHECK(event(0, 5, "RESULT;CANCEL;DISCONNECTED"));
    login(1, "beta");
    CHECK(event(1, 5, "RESULT;CANCEL;DISCONNECTED"));
    finish();

    begin("late-move-does-not-win-race-with-tick", 2, 1);
    start_pair();
    for (int i = 0; i < 2; ++i) {
        advance(20);
        request(0, 6, "PING", NULL);
        request(1, 6, "PING", NULL);
    }
    h.s.now += 20;
    request(0, 5, "MOVE;0;0", "LOBBY_NOT_FOUND");
    CHECK(event(1, 5, "RESULT;CANCEL;INACTIVE;X"));
    CHECK(!h.s.rooms[0].game.active);
    finish();

    begin("silent-survivor-must-not-receive-walkover", 2, 1);
    start_pair();
    disconnect(0);
    /* Timeout sweep delayed until both the match and peer idle limits passed. */
    advance(60);
    login(1, "beta");
    CHECK(event(1, 5, "RESULT;CANCEL;DISCONNECTED"));
    finish();
}

int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IOLBF, 0);
    if (argc == 2 && strcmp(argv[1], "--match-timers") == 0) {
        match_timers();
        puts("PASS match timers");
        return 0;
    }
    if (argc == 2 && strcmp(argv[1], "--pending-disconnect") == 0) {
        pending_disconnect();
        puts("PASS pending-disconnect regression");
        return 0;
    }
    CHECK(argc <= 4);
    uint32_t first_seed = argc > 1 ? argument(argv[1]) : UINT32_C(0xc11b7f14);
    unsigned steps = argc > 2 ? argument(argv[2]) : 4000;
    unsigned runs = argc > 3 ? argument(argv[3]) : 16;
#ifdef STATE_STRESS_CALLOC
    allocation_failures();
#endif
    guest_sessions();
    credentials();
    bad_commands();
    queued_list_replies();
    recovery_and_capacity();
    lifetime_edges();
    registry(2);
    registry(1024);
    completed_games();
    waiting_room_keeps_remaining_player();
    forfeit_reaches_offline_opponent();
    accounts_never_block_guests();
    output_limit();
    printf("PASS directed cases=%u commands=%" PRIu64 " checks=%" PRIu64 "\n",
           totals.cases, totals.commands, totals.checks);
    for (unsigned i = 0; i < runs; ++i) {
        uint32_t next_seed = first_seed + i * UINT32_C(0x9e3779b9);
        randomized(next_seed ? next_seed : 1, steps);
    }
    printf("CORE PASS cases=%u commands=%" PRIu64 " checks=%" PRIu64 " transitions=%" PRIu64
           " frames=%" PRIu64 " received-bytes=%" PRIu64 "\n", totals.cases, totals.commands,
           totals.checks, totals.transitions, totals.frames, totals.bytes);
    seed = 0; step = 0;
    pending_disconnect();
    printf("PASS ALL cases=%u commands=%" PRIu64 " checks=%" PRIu64 " transitions=%" PRIu64
           " frames=%" PRIu64 " received-bytes=%" PRIu64 "\n", totals.cases, totals.commands,
           totals.checks, totals.transitions, totals.frames, totals.bytes);
    return 0;
}
