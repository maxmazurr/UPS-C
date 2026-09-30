#ifndef SERVER_HANDLER_HPP
#define SERVER_HANDLER_HPP

#include <cstddef>
#include <memory>

class ClientManager;
class LobbyManager;

void runServer(int listener,
               size_t maxConnections,
               const std::shared_ptr<ClientManager>& clientManager,
               LobbyManager& lobbyManager);

#endif
