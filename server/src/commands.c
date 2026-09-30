#include "server.h"
#include "logger.h"

#include <stdint.h>
#include <stdio.h>
#include <string.h>

static const char *register_user(Server *server, Connection *client, Field *fields, size_t count) {
    if (client->session) return "USER_ALREADY_LOGGED_IN";
    if (count != 3 || !field_valid(fields[0], 32) || !field_valid(fields[1], 128) ||
        !field_valid(fields[2], 64)) return "INVALID_MESSAGE_FORMAT";
    server_timeouts(server);
    if (client->registered_account) return "REGISTRATION_LIMIT_REACHED";
    User *available = NULL;
    for (size_t i = 0; i < server->user_capacity; ++i) {
        User *user = &server->users[i];
        if (!user->used) { if (!available) available = user; }
        else if (field_equal(fields[0], user->login)) return "USER_ALREADY_EXISTS";
    }
    if (!available) return "REGISTRATION_FULL";
    field_copy(fields[0], available->login, sizeof(available->login));
    field_copy(fields[1], available->password, sizeof(available->password));
    field_copy(fields[2], available->name, sizeof(available->name));
    available->used = true;
    available->registration_expires = server->now + 30;
    client->registered_account = true;
    logger_event("REGISTERED", available->login, NULL);
    server_reply(server, client, 0, true, "REGISTER_OK");
    return NULL;
}

static const char *login_user(Server *server, Connection *client, Field *fields, size_t count) {
    if (count != 2 || !field_valid(fields[0], 32) || !field_valid(fields[1], 128))
        return "INVALID_MESSAGE_FORMAT";
    server_timeouts(server);
    if (client->remove) return NULL;
    User *user = NULL;
    for (size_t i = 0; i < server->user_capacity; ++i)
        if (server->users[i].used && field_equal(fields[0], server->users[i].login)) {
            user = &server->users[i];
            break;
        }
    if (!user) return "USER_NOT_FOUND";
    if (!field_equal(fields[1], user->password)) return "INVALID_CREDENTIALS";
    if (client->session) {
        if (client->session->user != user) return "USER_HAS_ALREADY_LOGGED_IN_VIA_ANOTHER_CLIENT";
        server_reply(server, client, 1, true, "LOGIN_OK");
        return NULL;
    }
    Session *session = NULL, *available = NULL;
    for (int i = 0; i < server->config.max_players; ++i) {
        Session *candidate = &server->sessions[i];
        if (!candidate->user && !available) available = candidate;
        if (candidate->user == user) session = candidate;
    }
    bool reconnect = session != NULL;
    if (session && session->state == SESSION_ONLINE)
        return "USER_HAS_ALREADY_LOGGED_IN_VIA_ANOTHER_CLIENT";
    if (!session) {
        if (!available) return "SERVER_FULL";
        session = available;
        *session = (Session){.user = user};
        user->registration_expires = 0;
    }
    session->state = SESSION_ONLINE;
    session->connection = client;
    session->last_seen = server->now;
    session->disconnected_at = 0;
    client->session = session;
    server_reply(server, client, 1, true, "LOGIN_OK");
    Room *room = session->room;
    if (room && session_online(room->players[0]) && session_online(room->players[1]))
        game_resume(&room->game);
    room_send_state(server, session);
    if (reconnect) {
        if (room) {
            Session *opponent = room->players[room->players[0] == session ? 1 : 0];
            if (session_online(opponent))
                server_reply(server, opponent->connection, 5, true, "OPP_BACK");
            room_restore(server, session);
        }
        server->menu_dirty = true;
    }
    logger_event(reconnect ? "RECONNECTED" : "LOGIN", user->login, room ? room->name : NULL);
    return NULL;
}

static const char *change_room(Server *server, Connection *client, int opcode, Field *fields, size_t count) {
    if (count != 1 || !field_valid(fields[0], 16)) return "INVALID_MESSAGE_FORMAT";
    if (!session_online(client->session)) return "UNAUTHORIZED";
    Room *room = NULL;
    for (int i = 0; i < server->config.lobby_count; ++i)
        if (field_equal(fields[0], server->rooms[i].name)) room = &server->rooms[i];
    if (!room) return "LOBBY_NOT_FOUND";
    Session *session = client->session;
    if (opcode == 3) {
        if (session->room) return "YOU_ARE_ALREADY_IN_ANOTHER_LOBBY";
        int slot = room->players[0] ? 1 : 0;
        if (room->players[slot]) return "LOBBY_IS_FULL";
        room->players[slot] = session;
        room->ready[slot] = false;
        session->room = room;
        server_reply(server, client, 3, true, "JOIN_OK");
        for (int i = 0; i < 2; ++i) room_send_state(server, room->players[i]);
    } else {
        if (session->room != room) return "USER_NOT_IN_LOBBY";
        room_depart(server, session, false);
        server_reply(server, client, 4, true, "LEAVE_OK");
    }
    server->menu_dirty = true;
    logger_event(opcode == 3 ? "JOIN" : "LEAVE", session->user->login, room->name);
    return NULL;
}

static const char *ready(Server *server, Connection *client, size_t count) {
    if (count != 1) return "INVALID_MESSAGE_FORMAT";
    Session *session = client->session;
    Room *room = session->room;
    if (!room) return "LOBBY_NOT_FOUND";
    if (room->game.active) return "GAME_ALREADY_STARTED";
    int self = room->players[0] == session ? 0 : 1;
    bool changed = !room->ready[self];
    room->ready[self] = true;
    if (changed) room_send_state(server, room->players[1 - self]);
    /* Keep diagnostic traffic on the isolated writer, including repeated READY. */
    logger_event("READY", session->user->login, room->name);
    server_reply(server, client, 5, true, "READY_OK");
    return NULL;
}

static const char *move(Server *server, Connection *client, Field *fields, size_t count) {
    if (count != 3) return "INVALID_MESSAGE_FORMAT";
    int row, column;
    if (!field_int(fields[1], &row) || !field_int(fields[2], &column)) return "INVALID_MESSAGE_FORMAT";
    if (row < 0 || row >= GAME_BOARD_SIZE || column < 0 || column >= GAME_BOARD_SIZE)
        return "INVALID_MOVE";
    Room *room = client->session->room;
    if (!room) return "LOBBY_NOT_FOUND";
    /* A failed peer may be marked for removal earlier in this poll batch,
     * before cleanup has paused the game. Do not accept a move in that gap. */
    if (!room->game.active || room->game.paused ||
        !session_online(room->players[0]) || !session_online(room->players[1]))
        return "GAME_NOT_STARTED";
    char symbol = room->players[0] == client->session ? 'X' : 'O';
    if (room->game.turn != symbol) return "NOT_YOUR_TURN";
    if (!game_make_move(&room->game, symbol, row, column)) return "INVALID_MOVE";
    char payload[64];
    snprintf(payload, sizeof(payload), "UPDATE;%d;%d;%c", row, column, symbol);
    room_broadcast(server, room, payload);
    if (game_has_won(&room->game, symbol)) {
        logger_event(symbol == 'X' ? "GAME_WIN_X" : "GAME_WIN_O", client->session->user->login, room->name);
        snprintf(payload, sizeof(payload), "END;WIN;%c", symbol);
        room_broadcast(server, room, payload);
        room_reset(server, room);
    } else if (game_is_full(&room->game)) {
        logger_event("GAME_DRAW", client->session->user->login, room->name);
        room_broadcast(server, room, "END;DRAW");
        room_reset(server, room);
    } else {
        game_switch_turn(&room->game);
        snprintf(payload, sizeof(payload), "TURN;%c", room->game.turn);
        room_broadcast(server, room, payload);
    }
    server_reply(server, client, 5, true, "MOVE_OK");
    return NULL;
}

const char *command_process(Server *server, Connection *client, int opcode,
                            const char *payload, size_t length) {
    for (size_t i = 0; i < length; ++i)
        if ((unsigned char)payload[i] < 32 || (unsigned char)payload[i] == 127)
            return "INVALID_MESSAGE_FORMAT";
    if (opcode >= 2 && opcode <= 4 && !connection_allow_lobby_action(client, server->now))
        return "RATE_LIMITED";
    Field fields[4];
    size_t count = protocol_split(payload, length, fields, 4);
    /* Keep the first field available even for overlong game commands so unknown
     * subtypes still receive the same error as the previous server. */
    if (count == SIZE_MAX) {
        size_t first = 0;
        while (first < length && payload[first] != ';') ++first;
        fields[0] = (Field){payload, first};
    }
    switch (opcode) {
    case 0: return register_user(server, client, fields, count);
    case 1: return login_user(server, client, fields, count);
    case 2:
        if (length != 0) return "INVALID_MESSAGE_FORMAT";
        if (!session_online(client->session)) return "UNAUTHORIZED";
        server_send_menu(server, client, false);
        return NULL;
    case 3: case 4: return change_room(server, client, opcode, fields, count);
    case 5:
        if (!session_online(client->session)) return "UNAUTHORIZED";
        if (field_equal(fields[0], "READY")) return ready(server, client, count);
        if (field_equal(fields[0], "MOVE")) return move(server, client, fields, count);
        return "UNKNOWN_GAME_SUBTYPE";
    case 6:
        if (length != 4 || memcmp(payload, "PING", 4) != 0) return "INVALID_PING_FORMAT";
        server_reply(server, client, 6, true, "PONG");
        return NULL;
    default: return "UNKNOWN_OPCODE";
    }
}
