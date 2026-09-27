#include "ClientAutoRemove.hpp"
#include "Logger.hpp"

#include <algorithm>

using std::lock_guard;
using std::mutex;
using std::shared_ptr;

ClientAutoRemove::ClientAutoRemove(list<shared_ptr<ClientConnection>>& clients,
                                   shared_ptr<ClientConnection> client,
                                   mutex& clientMutex,
                                   LobbyManager& lobbyManager)
    : clients(clients),
      client(std::move(client)),
      clientMutex(clientMutex),
      lobbyManager(lobbyManager)
{
}

ClientAutoRemove::~ClientAutoRemove() {
    try {
        if (client) {
            if (auto mgr = client->getManager().lock()) {
                mgr->onClientDisconnect(client, lobbyManager);
            }
        }
    } catch (const std::exception& e) {
        Logger::instance().warn(
            "Error in ClientAutoRemove disconnect: " + std::string(e.what())
        );
    }

    lock_guard<mutex> lock(clientMutex);
    clients.remove_if([this](const shared_ptr<ClientConnection>& c) {
        return c == client;
    });
}
