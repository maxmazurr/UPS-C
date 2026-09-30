#ifndef SERVER_CLIENTMANAGER_HPP
#define SERVER_CLIENTMANAGER_HPP

#include "User.hpp"
#include "UserSession.hpp"

#include <unordered_map>
#include <string>
#include <list>
#include <memory>

using std::string;
using std::shared_ptr;
using std::list;
using std::unordered_map;

class ClientConnection;
class LobbyManager;
class Lobby;

/**
 * @brief Central manager for connected clients, users and sessions.
 * All state is accessed exclusively by the server's single poll loop.
 *
 */
class ClientManager {
public:
    explicit ClientManager(size_t maxPlayers);

private:
    list<shared_ptr<ClientConnection>> clients;              ///< All currently connected clients.
    unordered_map<string, shared_ptr<User>> users;           ///< Registered users indexed by login.
    unordered_map<string, shared_ptr<UserSession>> sessions; ///< Active user sessions indexed by login.
    size_t maxPlayers;
    unordered_map<string, std::chrono::steady_clock::time_point> pendingRegistrations;
    void expireRegistrations();
    bool lobbyListDirty = false;
    std::chrono::steady_clock::time_point nextLobbyBroadcast{};

public:

    /**
     * @brief Registers a new client connection.
     *
     * Creates a ClientConnection object and stores it in the internal list.
     *
     * @param socket Client socket descriptor.
     * @param address Client network address.
     * @return Shared pointer to the created ClientConnection.
     */
    shared_ptr<ClientConnection> addClient(int socket, const string& address);

    /**
     * @brief Returns a snapshot of connected clients for safe removal during iteration.
     *
     * @return List of active client connections.
     */
    list<shared_ptr<ClientConnection>> getClientsSnapshot();
    void removeClient(const shared_ptr<ClientConnection>& client);

    /**
     * @brief Registers a new user.
     *
     * Validates input data and creates a new User instance.
     * This is a simplified in-memory implementation.
     *
     * @param opcode Request opcode.
     * @param login User login.
     * @param password User password.
     * @param name User display name.
     * @return Response message (ACK).
     */
    string registerUser(const string& opcode,
                        const string& login,
                        const string& password,
                        const string& name,
                        ClientConnection& client);

    /**
     * @brief Handles user login and session creation.
     *
     * Creates a new session or restores an existing one
     * in case of a valid reconnect.
     *
     * @param opcode Request opcode.
     * @param login User login.
     * @param password User password.
     * @param client Client connection initiating login.
     * @param lobbyManager Lobby manager (used for reconnect handling).
     * @return Response message (ACK or empty for reconnect flow).
     */
    string loginUser(const string& opcode,
                     const string& login,
                     const string& password,
                     shared_ptr<ClientConnection> client,
                     LobbyManager& lobbyManager);

    /**
     * @brief Broadcasts updated lobby list to all online users.
     *
     * @param lobbyManager Lobby manager providing lobby state.
     */
    void broadcastLobbyList(LobbyManager& lobbyManager);
    void flushLobbyList(LobbyManager& lobbyManager);
    void sendRoomState(const shared_ptr<UserSession>& session, const shared_ptr<Lobby>& lobby);

    /**
     * @brief Sends a message to a specific user by login.
     *
     * @param login Target user login.
     * @param message Protocol message to send.
     */
    void sendMessageToUser(const string& login, const string& message);

    /**
     * @brief Broadcasts a message to all players in a lobby.
     *
     * @param lobby Target lobby.
     * @param message Protocol message to broadcast.
     */
    void broadcastToLobby(const shared_ptr<Lobby>& lobby,
                          const string& message);

    /**
     * @brief Handles client disconnect event.
     *
     * Marks session as offline and triggers short-disconnect logic.
     *
     * @param client Disconnected client.
     * @param lobbyManager Lobby manager instance.
     */
    void onClientDisconnect(const shared_ptr<ClientConnection>& client,
                            LobbyManager& lobbyManager);

    /** Applies the 30/60/120-second idle and disconnect lifecycle. */
    void checkSessionTimeouts(LobbyManager& lobbyManager);

    /**
     * @brief Returns a snapshot copy of all active sessions.
     *
     * Used for safe iteration while allowing removals during iteration.
     *
     * @return Map of user sessions indexed by login.
     */
    unordered_map<string, shared_ptr<UserSession>> getSessionsSnapshot();

    /**
     * @brief Permanently removes a user session.
     *
     * Used after long-term disconnect expiration.
     *
     * @param login User login whose session should be removed.
     */
    void removeSession(const string& login);

};

#endif // SERVER_CLIENTMANAGER_HPP
