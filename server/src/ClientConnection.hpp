#ifndef SERVER_CLIENTCONNECTION_HPP
#define SERVER_CLIENTCONNECTION_HPP

#include <string>
#include <memory>
#include <chrono>
#include <cstddef>

using std::string;
using std::weak_ptr;
using std::shared_ptr;

class UserSession;

/**
 * @brief Represents a single active TCP client connection.
 *
 * Holds low-level connection data such as socket descriptor and
 * remote address. Does not contain user identity or game logic.
 */
class ClientConnection {
private:
    int client_socket;                 ///< Client socket descriptor
    string addr;                       ///< Client IP address
    weak_ptr<UserSession> session;     ///< Associated user session (if logged in)
    size_t lobbyListOffset = string::npos;
    size_t lobbyListLength = 0;
    double lobbyTokens = 12;
    std::chrono::steady_clock::time_point lobbyRateUpdated = std::chrono::steady_clock::now();

public:
    // Transport state is owned by the single runServer poll loop.
    string input;
    string output;
    size_t sent = 0;
    unsigned invalidMessages = 0;
    bool registeredAccount = false;
    bool remove = false;
    bool readClosed = false;
    bool disconnectNotified = false;
    std::chrono::steady_clock::time_point acceptedAt;
    std::chrono::steady_clock::time_point frameStartedAt;
    std::chrono::steady_clock::time_point outputProgressAt;

    /**
     * @brief Constructs a new client connection.
     * @param socket Client socket descriptor.
     * @param address Remote client address.
     */
    ClientConnection(int socket, const string& address);
    ~ClientConnection();

    ClientConnection(const ClientConnection&) = delete;
    ClientConnection& operator=(const ClientConnection&) = delete;

    /**
     * @brief Returns the client socket descriptor.
     * @return Client socket descriptor.
     */
    int getClientSocket() const;

    /**
     * @brief Closes the owned socket, if it is still open.
     *
     * Safe to call more than once. A descriptor value of 0 is valid.
     */
    void closeSocket() noexcept;

    /**
     * @brief Returns the client remote address.
     * @return Client address string.
     */
    const string& getAddr() const;

    /**
     * @brief Assigns a user session to this connection.
     * @param newSession User session to associate.
     */
    void setSession(const shared_ptr<UserSession>& newSession);

    /**
     * @brief Returns the associated user session.
     * @return Weak pointer to the user session.
     */
    weak_ptr<UserSession> getSession() const;

    bool queueMessage(const string& message);
    bool queueLobbyList(const string& message);
    bool allowLobbyAction();
    void clearOutput();
    size_t pendingOutput() const;
};

#endif // SERVER_CLIENTCONNECTION_HPP
