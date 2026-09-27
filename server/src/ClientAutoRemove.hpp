#ifndef SERVER_CLIENTAUTOREMOVE_HPP
#define SERVER_CLIENTAUTOREMOVE_HPP

#include "ClientConnection.hpp"
#include "ClientManager.hpp"
#include "LobbyManager.hpp"

#include <list>
#include <memory>
#include <mutex>

using std::list;
using std::shared_ptr;
using std::mutex;

/**
 * @brief RAII helper that removes a client from ClientManager
 *        and performs cleanup when the object goes out of scope.
 */
class ClientAutoRemove {
private:
    list<shared_ptr<ClientConnection>>& clients;   ///< Reference to client list.
    shared_ptr<ClientConnection> client;           ///< Client being tracked.
    mutex& clientMutex;                            ///< Mutex for list protection.
    LobbyManager& lobbyManager;                    ///< Lobby manager for cleanup.

public:
    ClientAutoRemove(list<shared_ptr<ClientConnection>>& clients,
                     shared_ptr<ClientConnection> client,
                     mutex& clientMutex,
                     LobbyManager& lobbyManager);

    ~ClientAutoRemove();
};

#endif // SERVER_CLIENTAUTOREMOVE_HPP
