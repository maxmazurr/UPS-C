#include "server.h"
#include "logger.h"

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

bool server_init(Server *server, const Config *config) {
    *server = (Server){.config = *config, .now = monotonic_seconds()};
    server->user_capacity = (size_t)config->max_players * 4;
    if (server->user_capacity < 64) server->user_capacity = 64;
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

bool session_online(const Session *session) {
    return session && session->user && session->state == SESSION_ONLINE &&
        session->connection && !session->connection->remove &&
        session->connection->fd >= 0 && session->connection->session == session;
}

static void queue_payload(Server *server, Connection *client, int opcode,
                          const char *payload, size_t length, bool replace_menu) {
    if (!client || client->remove || client->fd < 0) return;
    char frame[PROTOCOL_MAX_FRAME];
    size_t size = protocol_encode(frame, sizeof(frame), opcode, payload, length);
    if (size == 0) { client->remove = true; return; }
    connection_queue(client, frame, size, replace_menu, server->now);
}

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

void server_reply(Server *server, Connection *client, int opcode, bool ok, const char *message) {
    server_send(server, client, opcode, "%d;%s", ok ? 1 : 0, message);
}

void room_broadcast(Server *server, Room *room, const char *payload) {
    for (int i = 0; i < 2; ++i)
        if (session_online(room->players[i]))
            server_send(server, room->players[i]->connection, 5, "%s", payload);
}

void room_send_state(Server *server, Session *session) {
    if (!session_online(session)) return;
    Room *room = session->room;
    if (!room) {
        server_send(server, session->connection, 5, "STATE;-1;GENERAL;0;;0;NONE;WAITING");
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
    server_send(server, session->connection, 5, "STATE;%d;%s;%d;%s;%d;%s;%s",
                room->index, room->name, room->ready[self],
                opponent ? opponent->user->login : "", opponent ? room->ready[1 - self] : 0,
                status, phase);
}

void room_restore(Server *server, Session *session) {
    Room *room = session->room;
    if (!room || !room->game.active) return;
    Connection *client = session->connection;
    server_send(server, client, 5, "RESTORE;%c", room->players[0] == session ? 'X' : 'O');
    for (int row = 0; row < GAME_BOARD_SIZE; ++row)
        for (int col = 0; col < GAME_BOARD_SIZE; ++col)
            if (room->game.board[row][col] != ' ')
                server_send(server, client, 5, "UPDATE;%d;%d;%c", row, col, room->game.board[row][col]);
    server_send(server, client, 5, "TURN;%c", room->game.turn);
}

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
    server->menu_dirty = true;
}

void room_depart(Server *server, Session *session, bool final_disconnect) {
    Room *room = session->room;
    if (!room) return;
    if (room->game.active) logger_event("GAME_ABANDONED", session->user->login, room->name);
    for (int i = 0; i < 2; ++i) {
        Session *opponent = room->players[i];
        if (opponent == session || !session_online(opponent)) continue;
        if (room->game.active || final_disconnect)
            server_reply(server, opponent->connection, 5, true, "OPP_DISCONNECTED");
        if (room->game.active)
            server_send(server, opponent->connection, 5, "END;WIN;%c", i == 0 ? 'X' : 'O');
    }
    room_reset(server, room);
}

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
        room_broadcast(server, session->room, "1;OPP_SHORT_LOSS");
        game_pause(&session->room->game);
    }
    server->menu_dirty = true;
}

void server_timeouts(Server *server) {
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
            if (server->now - session->last_seen >= 30)
                server_disconnect(server, session->connection);
        } else if (server->now - session->disconnected_at >= 120) {
            logger_event("SESSION_EXPIRED", session->user->login, session->room ? session->room->name : NULL);
            room_depart(server, session, true);
            *session = (Session){0};
        } else if (session->state == SESSION_SHORT_LOSS && server->now - session->disconnected_at >= 60) {
            session->state = SESSION_LONG_LOSS;
            logger_event("LONG_LOSS", session->user->login, session->room ? session->room->name : NULL);
            if (session->room) room_broadcast(server, session->room, "1;OPP_LONG_LOSS");
        }
    }
}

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
    queue_payload(server, client, 2, menu, used, replace_snapshot);
}

void server_tick(Server *server) {
    for (int i = 0; i < server->config.lobby_count; ++i) {
        Room *room = &server->rooms[i];
        if (room->game.active || !room->ready[0] || !room->ready[1] ||
            !session_online(room->players[0]) || !session_online(room->players[1])) continue;
        game_start(&room->game);
        logger_event("GAME_START", room->players[0]->user->login, room->name);
        room->ready[0] = room->ready[1] = false;
        for (int j = 0; j < 2; ++j)
            server_send(server, room->players[j]->connection, 5, "START;%c", j == 0 ? 'X' : 'O');
        room_broadcast(server, room, "TURN;X");
        server->menu_dirty = true;
    }
    if (!server->menu_dirty || server->now < server->next_menu_at) return;
    server->menu_dirty = false;
    server->next_menu_at = server->now + 0.25;
    for (size_t i = 0; i < server->connection_capacity; ++i) {
        Connection *client = server->connections[i];
        if (client && !client->read_closed && session_online(client->session))
            server_send_menu(server, client, true);
    }
}
