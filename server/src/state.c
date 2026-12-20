/**
 * @file state.c
 * @brief Server session/room lifecycle, broadcasts, reconnect restoration, and match timers.
 * @author Maksym Mazur
 * @project KIV/UPS - Network Tic-Tac-Toe (10x10, five-in-a-row)
 */
#include "server.h"
#include "logger.h"

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>

/* Room-list changes are combined into at most four broadcasts per second. */
static const double MENU_INTERVAL_SECONDS = 0.25;

/* Allocate the tables of users, sessions, rooms and connections
 * for the configured limits; they never grow. There are four
 * registered accounts per player slot, at least 64. */
bool server_init(Server *server, const Config *config) {
    *server = (Server){.config = *config, .now = monotonic_seconds()};
    server->account_capacity = (size_t)config->max_players * 4;
    if (server->account_capacity < 64) server->account_capacity = 64;
    server->user_capacity = server->account_capacity + (size_t)config->max_players;
    server->connection_capacity = (size_t)config->max_players * 2 + 16;
    server->users = calloc(server->user_capacity, sizeof(*server->users));
    server->sessions = calloc((size_t)config->max_players, sizeof(*server->sessions));
    server->rooms = calloc((size_t)config->lobby_count, sizeof(*server->rooms));
    server->connections = calloc(server->connection_capacity, sizeof(*server->connections));
    if (!server->users || !server->sessions || !server->rooms || !server->connections) {
        server_destroy(server);
        return false;
    }
    for (int i = 0; i < config->lobby_count; ++i) {
        server->rooms[i].index = i;
        snprintf(server->rooms[i].name, sizeof(server->rooms[i].name), "Lobby%d", i + 1);
    }
    return true;
}

/* Free all connections and tables; also safe after an unsuccessful server_init. */
void server_destroy(Server *server) {
    if (server->connections) {
        for (size_t i = 0; i < server->connection_capacity; ++i) {
            if (!server->connections[i]) continue;
            connection_destroy(server->connections[i]);
            free(server->connections[i]);
        }
    }
    free(server->connections);
    free(server->rooms);
    free(server->sessions);
    free(server->users);
    *server = (Server){0};
}

/* True if the player can receive messages now: not lost, and
 * with a live connection that is not about to be removed. */
bool session_online(const Session *session) {
    return session && session->user && session->state == SESSION_ONLINE &&
        session->connection && !session->connection->remove &&
        session->connection->fd >= 0 && session->connection->session == session;
}

/* Encode a payload and append it to the client's output queue. */
static void queue_payload(Server *server, Connection *client, int opcode,
                          const char *payload, size_t length, bool replace_menu) {
    if (!client || client->remove || client->fd < 0) return;
    char frame[PROTOCOL_MAX_FRAME];
    size_t size = protocol_encode(frame, sizeof(frame), opcode, payload, length);
    if (size == 0) { client->remove = true; return; }
    connection_queue(client, frame, size, replace_menu, server->now);
}

/* Send formatted text to one client. A text that does not fit
 * drops the client rather than sending an incomplete message. */
void server_send(Server *server, Connection *client, int opcode, const char *format, ...) {
    if (!client || client->remove || client->fd < 0) return;
    char payload[PROTOCOL_MAX_PAYLOAD + 1];
    va_list args;
    va_start(args, format);
    int length = vsnprintf(payload, sizeof(payload), format, args);
    va_end(args);
    if (length < 0 || (size_t)length >= sizeof(payload)) {
        client->remove = true;
        return;
    }
    queue_payload(server, client, opcode, payload, (size_t)length, false);
}

/* Answer a request: "1;CODE" if it was accepted, "0;CODE" if it was rejected. */
void server_reply(Server *server, Connection *client, int opcode, bool ok, const char *message) {
    server_send(server, client, opcode, "%d;%s", ok ? 1 : 0, message);
}

/* Send a game event to every online player in the room. */
void room_broadcast(Server *server, Room *room, const char *payload) {
    for (int i = 0; i < 2; ++i)
        if (session_online(room->players[i]))
            server_send(server, room->players[i]->connection, OP_GAME, "%s", payload);
}

/* Tell a player where they are: the room, readiness, the opponent
 * and the match phase. Outside a room the name is GENERAL. */
void room_send_state(Server *server, Session *session) {
    if (!session_online(session)) return;
    Room *room = session->room;
    if (!room) {
        server_send(server, session->connection, OP_GAME, "STATE;-1;GENERAL;0;;0;NONE;WAITING");
        return;
    }
    int self = room->players[0] == session ? 0 : 1;
    Session *opponent = room->players[1 - self];
    const char *status = "NONE";
    if (opponent) {
        status = opponent->state == SESSION_LONG_LOSS ? "LONG_LOSS" :
            session_online(opponent) ? "ONLINE" : "SHORT_LOSS";
    }
    const char *phase = !room->game.active ? "WAITING" : room->game.paused ? "PAUSED" : "ACTIVE";
    server_send(server, session->connection, OP_GAME, "STATE;%d;%s;%d;%s;%d;%s;%s",
                room->index, room->name, room->ready[self],
                opponent ? opponent->user->login : "", opponent ? room->ready[1 - self] : 0,
                status, phase);
}

/* After a reconnect send the running match again: the
 * player's symbol, all marks, the turn and the timer. */
void room_restore(Server *server, Session *session) {
    Room *room = session->room;
    if (!room || !room->game.active) return;
    Connection *client = session->connection;
    server_send(server, client, OP_GAME, "RESTORE;%c", room->players[0] == session ? 'X' : 'O');
    for (int row = 0; row < GAME_BOARD_SIZE; ++row)
        for (int col = 0; col < GAME_BOARD_SIZE; ++col)
            if (room->game.board[row][col] != ' ')
                server_send(server, client, OP_GAME, "UPDATE;%d;%d;%c", row, col, room->game.board[row][col]);
    server_send(server, client, OP_GAME, "TURN;%c", room->game.turn);
    room_send_timer(server, session);
}

/* Start a fresh turn. Reconnecting players keep the time left on the old one. */
void room_begin_turn(Server *server, Room *room) {
    room->turn_deadline = server->now + TURN_SECONDS;
    room->turn_remaining = TURN_SECONDS;

    char payload[16];
    snprintf(payload, sizeof(payload), "TURN;%c", room->game.turn);
    room_broadcast(server, room, payload);
    for (int i = 0; i < 2; ++i)
        room_send_timer(server, room->players[i]);
}

/* Deadlines belong to the event loop, never the client's clock or PINGs. */
void room_send_timer(Server *server, Session *session) {
    if (!session_online(session) || !session->room) return;
    Room *room = session->room;
    if (!room->game.active) return;
    double remaining = room->turn_deadline - server->now, limit = TURN_SECONDS;
    char symbol = room->game.turn;
    const char *kind = "TURN";
    if (room->game.paused) {
        remaining = limit = RECONNECT_SECONDS;
        kind = "RECONNECT";
        bool found = false;
        for (int i = 0; i < 2; ++i) {
            Session *player = room->players[i];
            if (player && player->state != SESSION_ONLINE) {
                double left = RECONNECT_SECONDS - (server->now - player->disconnected_at);
                if (!found || left < remaining) {
                    remaining = left;
                    symbol = i == 0 ? 'X' : 'O';
                    found = true;
                }
            }
        }
    }
    if (remaining < 0) remaining = 0;
    if (remaining > limit) remaining = limit;
    int milliseconds = (int)(remaining * 1000);
    server_send(server, session->connection, OP_GAME, "TIMER;%s;%c;%d", kind, symbol, milliseconds);
}

/* End a match when its time is up. If the player on turn did not
 * move for 60 s, nobody wins. If a lost player did not return
 * within 60 s, the online one wins, or nobody if both are away.
 * A player who is offline gets the result after reconnecting. */
void room_check_timeout(Server *server, Room *room) {
    if (!room || !room->game.active) return;
    bool online[2];
    for (int i = 0; i < 2; ++i)
        online[i] = session_online(room->players[i]) &&
            server->now - room->players[i]->last_seen < IDLE_SECONDS;
    char payload[64];
    if (room->game.paused) {
        bool expired = false;
        for (int i = 0; i < 2; ++i) {
            Session *player = room->players[i];
            if (player && player->state != SESSION_ONLINE &&
                server->now - player->disconnected_at >= RECONNECT_SECONDS) expired = true;
        }
        if (!expired) return;
        int winner = online[0] ? 0 : online[1] ? 1 : -1;
        if (winner >= 0)
            snprintf(payload, sizeof(payload), "RESULT;WIN;%c;DISCONNECTED", winner == 0 ? 'X' : 'O');
        else snprintf(payload, sizeof(payload), "RESULT;CANCEL;DISCONNECTED");
        logger_event("GAME_RECONNECT_TIMEOUT", NULL, room->name);
    } else {
        if (server->now < room->turn_deadline) return;
        snprintf(payload, sizeof(payload), "RESULT;CANCEL;INACTIVE;%c", room->game.turn);
        logger_event("GAME_TURN_TIMEOUT", NULL, room->name);
    }
    for (int i = 0; i < 2; ++i) {
        Session *player = room->players[i];
        if (!player) continue;
        if (online[i]) server_send(server, player->connection, OP_GAME, "%s", payload);
        else snprintf(player->pending_end, sizeof(player->pending_end), "%s", payload);
    }
    room_reset(server, room);
}

/* Move both players back to the lobby and prepare the room for the next match. */
void room_reset(Server *server, Room *room) {
    for (int i = 0; i < 2; ++i) {
        if (room->players[i]) {
            room->players[i]->room = NULL;
            room_send_state(server, room->players[i]);
        }
        room->players[i] = NULL;
        room->ready[i] = false;
    }
    room->game = (Game){0};
    room->turn_deadline = room->turn_remaining = 0;
    server->menu_dirty = true;
}

/* Remove a player who left, or whose session expired
 * (final_disconnect). In a waiting room the other player
 * stays; a running match is lost by the one who leaves. */
void room_depart(Server *server, Session *session, bool final_disconnect) {
    Room *room = session->room;
    if (!room) return;
    int self = room->players[0] == session ? 0 : 1;
    Session *opponent = room->players[1 - self];
    if (!room->game.active) {
        /* Waiting room: only this player leaves. The other keeps waiting, with
         * its readiness, in the first seat (X in the next game). */
        if (final_disconnect && session_online(opponent))
            server_reply(server, opponent->connection, OP_GAME, true, "OPP_DISCONNECTED");
        room->players[0] = opponent;
        room->ready[0] = opponent && room->ready[1 - self];
        room->players[1] = NULL;
        room->ready[1] = false;
        session->room = NULL;
        room_send_state(server, session);
        room_send_state(server, opponent);
        server->menu_dirty = true;
        return;
    }
    /* Leaving or expiring during a match forfeits it to the opponent. */
    logger_event("GAME_ABANDONED", session->user->login, room->name);
    char result[16];
    snprintf(result, sizeof(result), "END;WIN;%c", self == 0 ? 'O' : 'X');
    if (session_online(opponent)) {
        server_reply(server, opponent->connection, OP_GAME, true, "OPP_DISCONNECTED");
        server_send(server, opponent->connection, OP_GAME, "%s", result);
    } else if (opponent) {
        /* Only temporarily offline: keep the forfeit for the reattach, the same
         * way a missed timeout result is kept. */
        snprintf(opponent->pending_end, sizeof(opponent->pending_end), "%s", result);
    }
    room_reset(server, room);
}

/* Close a connection but keep its session for a return. The player
 * becomes SHORT_LOSS, a running match is paused and the opponent is told. */
void server_disconnect(Server *server, Connection *client) {
    Session *session = client->session;
    client->session = NULL;
    client->remove = true;
    connection_close(client);
    if (!session || session->connection != client) return;
    session->connection = NULL;
    if (session->state != SESSION_ONLINE) return;
    session->state = SESSION_SHORT_LOSS;
    session->disconnected_at = server->now;
    logger_event("SHORT_LOSS", session->user->login, session->room ? session->room->name : NULL);
    if (session->room) {
        /* An already expired turn cannot be extended by dropping the socket. */
        room_check_timeout(server, session->room);
    }
    if (session->room) {
        Room *room = session->room;
        if (room->game.active && !room->game.paused)
            room->turn_remaining = room->turn_deadline - server->now;
        room_broadcast(server, session->room, "1;OPP_SHORT_LOSS");
        game_pause(&session->room->game);
        for (int i = 0; i < 2; ++i) room_send_timer(server, room->players[i]);
    }
    server->menu_dirty = true;
}

/* Apply all time limits: end expired matches, delete unused
 * accounts, disconnect silent clients (30 s), and mark a lost
 * player as LONG_LOSS (60 s) or forget the session (120 s). */
void server_timeouts(Server *server) {
    /* Resolve expired matches before freeing retained sessions. */
    for (int i = 0; i < server->config.lobby_count; ++i)
        room_check_timeout(server, &server->rooms[i]);
    for (size_t i = 0; i < server->user_capacity; ++i) {
        User *user = &server->users[i];
        if (user->used && user->registration_expires > 0 && server->now >= user->registration_expires) {
            logger_event("REGISTRATION_EXPIRED", user->login, NULL);
            *user = (User){0};
        }
    }
    for (int i = 0; i < server->config.max_players; ++i) {
        Session *session = &server->sessions[i];
        if (!session->user) continue;
        if (session->state == SESSION_ONLINE) {
            if (server->now - session->last_seen >= IDLE_SECONDS)
                server_disconnect(server, session->connection);
        } else if (server->now - session->disconnected_at >= SESSION_SECONDS) {
            logger_event("SESSION_EXPIRED", session->user->login, session->room ? session->room->name : NULL);
            room_depart(server, session, true);
            if (session->user->guest) *session->user = (User){0};
            *session = (Session){0};
        } else if (session->state == SESSION_SHORT_LOSS &&
                   server->now - session->disconnected_at >= LONG_LOSS_SECONDS) {
            session->state = SESSION_LONG_LOSS;
            logger_event("LONG_LOSS", session->user->login, session->room ? session->room->name : NULL);
            if (session->room) room_broadcast(server, session->room, "1;OPP_LONG_LOSS");
        }
    }
}

/* Send the room list, for example 1;MENU[LOBBY[0;Lobby1;1/2;0;Alex];LOBBY[...]]:
 * index, name, players, whether a match is running, and the player names. */
void server_send_menu(Server *server, Connection *client, bool replace_snapshot) {
    char menu[PROTOCOL_MAX_PAYLOAD + 1] = "1;MENU[";
    size_t used = 7;
    for (int i = 0; i < server->config.lobby_count; ++i) {
        Room *room = &server->rooms[i];
        int count = (room->players[0] != NULL) + (room->players[1] != NULL);
        int added = snprintf(menu + used, sizeof(menu) - used, "%sLOBBY[%d;%s;%d/2;%d;%s%s%s]",
            i ? ";" : "", room->index, room->name, count, room->game.active ? 1 : 0,
            room->players[0] ? room->players[0]->user->name : "",
            room->players[1] ? "," : "", room->players[1] ? room->players[1]->user->name : "");
        if (added < 0 || (size_t)added >= sizeof(menu) - used) { client->remove = true; return; }
        used += (size_t)added;
    }
    if (used + 1 >= sizeof(menu)) { client->remove = true; return; }
    menu[used++] = ']';
    menu[used] = '\0';
    queue_payload(server, client, OP_LIST, menu, used, replace_snapshot);
}

/* Last step of each loop pass: start a match in every room where both
 * players are ready and online, and send the room list if something changed. */
void server_tick(Server *server) {
    for (int i = 0; i < server->config.lobby_count; ++i) {
        Room *room = &server->rooms[i];
        room_check_timeout(server, room);
        if (room->game.active || !room->ready[0] || !room->ready[1] ||
            !session_online(room->players[0]) || !session_online(room->players[1])) continue;
        game_start(&room->game);
        logger_event("GAME_START", room->players[0]->user->login, room->name);
        room->ready[0] = room->ready[1] = false;
        for (int j = 0; j < 2; ++j)
            server_send(server, room->players[j]->connection, OP_GAME, "START;%c", j == 0 ? 'X' : 'O');
        room_begin_turn(server, room);
        server->menu_dirty = true;
    }
    if (!server->menu_dirty || server->now < server->next_menu_at) return;
    server->menu_dirty = false;
    server->next_menu_at = server->now + MENU_INTERVAL_SECONDS;
    for (size_t i = 0; i < server->connection_capacity; ++i) {
        Connection *client = server->connections[i];
        if (client && !client->read_closed && session_online(client->session))
            server_send_menu(server, client, true);
    }
}
