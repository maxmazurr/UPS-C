/**
 * @file server.h
 * @brief Core server state structures, protocol opcodes, timeouts, and module interfaces.
 * @author Maksym Mazur
 * @project KIV/UPS - Network Tic-Tac-Toe (10x10, five-in-a-row)
 */
#ifndef UPS_SERVER_H
#define UPS_SERVER_H

#include "config.h"
#include "connection.h"
#include "game.h"
#include "protocol.h"

/* Wire opcodes (PROTOCOL.md). Replies use the opcode of their request; game
 * and room events use OP_GAME, room lists OP_LIST. */
enum {
    OP_REGISTER = 0, OP_LOGIN = 1, OP_LIST = 2, OP_JOIN = 3, OP_LEAVE = 4,
    OP_GAME = 5, OP_PING = 6, OP_GUEST = 7
};

/* Time limits in seconds, measured on the event loop's monotonic clock. */
enum {
    AUTH_SECONDS = 30,          /* a new connection must log in */
    FRAME_SECONDS = 10,         /* a started frame must be completed */
    OUTPUT_STALL_SECONDS = 30,  /* queued output must make progress */
    IDLE_SECONDS = 30,          /* silence that starts a short loss */
    LONG_LOSS_SECONDS = 60,     /* a short loss becomes a long one */
    SESSION_SECONDS = 120,      /* a disconnected session is forgotten */
    TURN_SECONDS = 60,          /* time for one move */
    RECONNECT_SECONDS = 60,     /* an active match waits for a lost player */
    REGISTRATION_SECONDS = 30   /* an account must be used for the first time */
};
enum { INVALID_MESSAGE_LIMIT = 3 }; /* rejected commands before the connection closes */

typedef struct User {
    bool used;
    bool guest;                 /* freed together with its retained session */
    char login[33], password[129], name[65];
    double registration_expires; /* zero after the first successful login */
} User;

typedef enum { SESSION_ONLINE, SESSION_SHORT_LOSS, SESSION_LONG_LOSS } SessionState;
typedef struct Room Room;
typedef struct Session {
    User *user;                 /* NULL marks a free slot */
    Connection *connection;
    Room *room;
    SessionState state;
    double last_seen, disconnected_at;
    char pending_end[64];       /* deliver a missed timeout result on reattach */
} Session;

struct Room {
    int index;
    char name[17];
    Session *players[2];        /* join order determines X and O */
    bool ready[2];
    Game game;
    double turn_deadline, turn_remaining;
};

typedef struct Server {
    Config config;
    User *users;
    Session *sessions;
    Room *rooms;
    Connection **connections;
    /* users[] holds registered accounts (at most account_capacity) and one
     * possible guest per session, so accounts can never crowd out guests. */
    size_t user_capacity, account_capacity, connection_capacity;
    double now, next_menu_at;
    bool menu_dirty;
} Server;

/* Server owns the fixed tables; occupied slots never move. Connections own fds
 * and buffers. Detach every borrowed reference before freeing/reusing a slot. */
bool server_init(Server *server, const Config *config);
void server_destroy(Server *server);
int server_run(Server *server, int listener);
bool session_online(const Session *session);
void server_send(Server *server, Connection *client, int opcode, const char *format, ...);
void server_reply(Server *server, Connection *client, int opcode, bool ok, const char *message);
void room_broadcast(Server *server, Room *room, const char *payload);
void room_send_state(Server *server, Session *session);
void room_restore(Server *server, Session *session);
void room_begin_turn(Server *server, Room *room);
void room_send_timer(Server *server, Session *session);
void room_check_timeout(Server *server, Room *room);
void room_reset(Server *server, Room *room);
void room_depart(Server *server, Session *session, bool final_disconnect);
void server_disconnect(Server *server, Connection *client);
void server_timeouts(Server *server);
void server_tick(Server *server);
/* Only unsolicited snapshots are replaceable; every LIST gets its own reply. */
void server_send_menu(Server *server, Connection *client, bool replace_snapshot);
/* NULL means success (responses already queued); otherwise the rejection code. */
const char *command_process(Server *server, Connection *client, int opcode,
                            const char *payload, size_t length);

#endif
