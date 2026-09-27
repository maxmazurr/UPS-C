#ifndef SERVER_CLIENTCONNECTION_HPP
#define SERVER_CLIENTCONNECTION_HPP

#include <string>
#include <memory>

using std::string;
using std::weak_ptr;
using std::shared_ptr;

class UserSession;
class ClientManager;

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
    weak_ptr<ClientManager> manager;   ///< Parent client manager

public:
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

    /**
     * @brief Assigns parent client manager.
     * @param clientManager Client manager instance.
     */
    void setManager(const shared_ptr<ClientManager>& clientManager);

    /**
     * @brief Returns parent client manager.
     * @return Weak pointer to the client manager.
     */
    weak_ptr<ClientManager> getManager() const;
};

#endif // SERVER_CLIENTCONNECTION_HPP
