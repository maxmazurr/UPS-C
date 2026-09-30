#ifndef UPS_SERVER_H
#define UPS_SERVER_H

#include "config.h"
#include "connection.h"
#include "game.h"
#include "protocol.h"

typedef struct User {
    bool used;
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
} Session;

struct Room {
    int index;
    char name[17];
    Session *players[2];        /* join order determines X and O */
    bool ready[2];
    Game game;
};

typedef struct Server {
    Config config;
    User *users;
    Session *sessions;
    Room *rooms;
    Connection **connections;
    size_t user_capacity, connection_capacity;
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
