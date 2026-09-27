#ifndef SERVER_HANDLER_HPP
#define SERVER_HANDLER_HPP

#include <memory>
#include <thread>
#include <unordered_map>

class ClientConnection;
class ClientManager;
class LobbyManager;

/**
 * @brief Handles communication with a single connected client.
 *
 * Runs in a dedicated thread and is responsible for:
 *  - reading raw protocol messages from the socket
 *  - parsing protocol headers and payloads
 *  - delegating message processing to MessageProcessor
 *  - sending responses back to the client
 *  - handling client disconnect and cleanup
 *
 * @param client Client connection instance.
 * @param clientManager Shared client manager instance.
 * @param threads Map of active client threads indexed by socket descriptor.
 * @param lobbyManager Lobby manager instance.
 */
void handle_client(
    std::shared_ptr<ClientConnection> client,
    std::shared_ptr<ClientManager> clientManager,
    std::unordered_map<int, std::thread>& threads,
    LobbyManager& lobbyManager
);

/**
 * @brief Periodically checks all client sessions for inactivity.
 *
 * Monitors session activity and triggers:
 *  - short disconnect (SHORT_LOSS)
 *  - long disconnect (LONG_LOSS)
 *  - final disconnect cleanup
 *
 * This function is intended to run in a background thread.
 *
 * @param clientManager Shared client manager instance.
 * @param lobbyManager Lobby manager instance.
 */
void checkClientsTimeout(
    std::shared_ptr<ClientManager> clientManager,
    LobbyManager& lobbyManager
);

#endif // SERVER_HANDLER_HPP
