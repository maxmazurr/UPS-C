#ifndef SERVER_USERSESSION_HPP
#define SERVER_USERSESSION_HPP

#include <memory>
#include <chrono>
#include <string>
#include "User.hpp"

using std::shared_ptr;
using std::weak_ptr;
using std::string;

class Lobby;
class ClientConnection;

/**
 * @brief Represents high-level connection state of a user session.
 */
enum class ConnectionState {
    ONLINE,         ///< Client is fully connected and active
    SHORT_LOSS,     ///< Short-term disconnect (auto-reconnect allowed)
    LONG_LOSS,      ///< Long-term disconnect (manual reconnect required)
    DISCONNECTED    ///< Session is permanently terminated
};

/**
 * @brief Represents runtime session data for a connected player.
 *
 * Stores connection state, timestamps, and relations to client connection
 * and lobby/game instance.
 */
class UserSession {
private:
    shared_ptr<User> user;              ///< Associated user identity
    weak_ptr<ClientConnection> client;  ///< Active client TCP connection
    weak_ptr<Lobby> lobby;              ///< Lobby or game the user belongs to

    ConnectionState state = ConnectionState::ONLINE; ///< Current connection state
    std::chrono::steady_clock::time_point lastSeen;        ///< Last received activity timestamp
    std::chrono::steady_clock::time_point disconnectSince; ///< Disconnect start timestamp

public:
    /**
     * @brief Constructs a new session for a connected user.
     * @param user Shared pointer to the associated user.
     */
    explicit UserSession(const shared_ptr<User>& user);

    /**
     * @brief Returns the associated user.
     * @return Shared pointer to the user.
     */
    shared_ptr<User> getUser() const;

    /**
     * @brief Assigns a new client connection (e.g. after reconnect).
     * @param newClient New client connection instance.
     */
    void setClient(const shared_ptr<ClientConnection>& newClient);

    /**
     * @brief Returns the current client connection.
     * @return Weak pointer to the client connection.
     */
    weak_ptr<ClientConnection> getClient() const;

    /**
     * @brief Assigns the lobby or game the user is part of.
     * @param newLobby Lobby instance.
     */
    void setLobby(const shared_ptr<Lobby>& newLobby);

    /**
     * @brief Returns the lobby the user belongs to.
     * @return Weak pointer to the lobby.
     */
    weak_ptr<Lobby> getLobby() const;

    /**
     * @brief Updates last activity timestamp to current time.
     */
    void updateLastSeen();

    /**
     * @brief Checks whether the user has been inactive longer than given timeout.
     * @param timeout Allowed inactivity duration.
     * @return True if inactive for longer than timeout.
     */
    bool isInactiveFor(std::chrono::seconds timeout) const;

    /**
     * @brief Returns current connection state.
     * @return Connection state value.
     */
    ConnectionState getState() const;

    /**
     * @brief Forces a connection state change.
     * @param newState New connection state.
     */
    void setState(ConnectionState newState);

    /**
     * @brief Marks the session as short-term disconnected.
     */
    void markShortLoss();

    /**
     * @brief Marks the session as long-term disconnected.
     */
    void markLongLoss();

    /**
     * @brief Marks the session as permanently disconnected.
     */
    void markDisconnectedFinal();

    /**
     * @brief Restores session state after successful reconnect.
     */
    void resetOnReconnect();

    /**
     * @brief Returns timestamp when disconnect started.
     * @return Disconnect start time.
     */
    std::chrono::steady_clock::time_point getDisconnectSince() const;

    /**
     * @brief Returns human-readable session state for debugging.
     * @return String representation of the session.
     */
    string toString() const;
};

#endif // SERVER_USERSESSION_HPP
