#ifndef SERVER_LOBBYMANAGER_HPP
#define SERVER_LOBBYMANAGER_HPP

#include "Lobby.hpp"
#include "UserSession.hpp"

#include <unordered_map>
#include <string>
#include <mutex>
#include <memory>

using std::unordered_map;
using std::mutex;
using std::string;
using std::shared_ptr;

class ClientManager;

/**
 * @brief Manages all active lobbies on the server.
 *
 * Responsible for lobby creation, player assignment,
 * and periodic lobby state updates.
 */
class LobbyManager {
private:
    unordered_map<string, shared_ptr<Lobby>> lobbies; ///< Map of lobbies indexed by name
    mutable mutex lobbyMutex;                          ///< Synchronization guard for lobbies

public:
    /**
     * @brief Constructs a lobby manager.
     */
    LobbyManager() = default;

    /**
     * @brief Creates a fixed number of lobbies at server startup.
     *
     * @param count Number of lobbies to create.
     * @param namePrefix Prefix used for lobby names.
     */
    void createLobby(int count, const string& namePrefix);

    /**
     * @brief Adds a player session to a lobby.
     *
     * @param opcode Request opcode.
     * @param lobbyName Target lobby name.
     * @param session Player session to add.
     * @param clientManager Client manager instance.
     * @return Result response string.
     */
    string addPlayerToLobby(const string& opcode,
                            const string& lobbyName,
                            shared_ptr<UserSession>& session,
                            ClientManager& clientManager);

    /**
     * @brief Removes a player session from a lobby.
     *
     * @param opcode Request opcode.
     * @param lobbyName Lobby name.
     * @param session Player session to remove.
     * @return Result response string.
     */
    string removePlayerFromLobby(const string& opcode,
                                 const string& lobbyName,
                                 shared_ptr<UserSession>& session);

    /**
     * @brief Returns string representation of all lobbies.
     *
     * @param shouldBeLocked Whether to acquire mutex before reading.
     * @return Lobby list representation.
     */
    string toString(bool shouldBeLocked = true);

    /**
     * @brief Finds the lobby containing the given player session.
     *
     * @param session Player session.
     * @return Shared pointer to the lobby or nullptr.
     */
    shared_ptr<Lobby> findLobbyByPlayer(const shared_ptr<UserSession>& session);

    /**
     * @brief Returns reference to internal lobby map.
     *
     * @return Map of lobbies.
     */
    unordered_map<string, shared_ptr<Lobby>>& getLobbies();

    /**
     * @brief Periodic lobby update.
     *
     * Starts games when lobby conditions are met.
     *
     * @param clientManager Client manager instance.
     */
    void tick(ClientManager& clientManager);

    /**
     * @brief Handles permanent player disconnect cleanup.
     *
     * @param session Disconnected player session.
     * @param clientManager Client manager instance.
     */
    void handlePlayerDisconnectedFinal(const shared_ptr<UserSession>& session,
                                       ClientManager& clientManager);
};

#endif // SERVER_LOBBYMANAGER_HPP
