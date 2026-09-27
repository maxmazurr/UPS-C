#ifndef SERVER_GAMEMANAGER_HPP
#define SERVER_GAMEMANAGER_HPP

#include <memory>
#include <string>
#include <vector>

class ClientManager;
class LobbyManager;
class ClientConnection;
class Lobby;
class UserSession;

/**
 * @brief Static utility class responsible for game-related logic.
 *
 * Handles in-game actions, game lifecycle events and
 * game state restoration during reconnect.
 *
 * This class does not store state itself and operates
 * only on provided lobby, session and game instances.
 */
class GameManager {
public:
    /**
     * @brief Handles READY game action from a player.
     *
     * Marks the player as ready in the lobby and returns ACK response.
     *
     * @param opcode Game opcode ("05").
     * @param client Client connection that sent the READY action.
     * @param clientManager Client manager instance (currently unused).
     * @param lobbyManager Lobby manager used to resolve player's lobby.
     * @param parts Parsed message parts (expects READY only).
     * @return Response message (ACK).
     */
    static std::string handlePlayerReady(const std::string& opcode,
                                         std::shared_ptr<ClientConnection>& client,
                                         ClientManager& clientManager,
                                         LobbyManager& lobbyManager,
                                         const std::vector<std::string>& parts);

    /**
     * @brief Starts a new game in the given lobby.
     *
     * Initializes the game, assigns symbols to players
     * and broadcasts START and initial TURN messages.
     *
     * @param opcode Game opcode ("05").
     * @param lobby Lobby in which the game should start.
     * @param clientManager Client manager used for message broadcasting.
     */
    static void startGameForLobby(const std::string& opcode,
                                  std::shared_ptr<Lobby> lobby,
                                  ClientManager& clientManager);

    /**
     * @brief Handles MOVE game action from a player.
     *
     * Validates move, updates game state, broadcasts board updates
     * and handles win/draw conditions.
     *
     * @param opcode Game opcode ("05").
     * @param client Client connection that sent the MOVE action.
     * @param clientManager Client manager used for message broadcasting.
     * @param lobbyManager Lobby manager used to resolve player's lobby.
     * @param parts Parsed message parts (expects MOVE;row;col).
     * @return Response message (ACK).
     */
    static std::string handleGameMove(const std::string& opcode,
                                      std::shared_ptr<ClientConnection>& client,
                                      ClientManager& clientManager,
                                      LobbyManager& lobbyManager,
                                      const std::vector<std::string>& parts);

    /**
     * @brief Restores full state for a reconnecting player.
     *
     * Sends RESTORE, board UPDATE messages and current TURN
     * to synchronize client with ongoing game state.
     *
     * @param lobby Lobby containing the active game.
     * @param targetSession Session of the reconnecting player.
     * @param clientManager Client manager used for sending messages.
     */
    static void restoreGameStateForPlayer(const std::shared_ptr<Lobby>& lobby,
                                          const std::shared_ptr<UserSession>& targetSession,
                                          ClientManager& clientManager);
};

#endif // SERVER_GAMEMANAGER_HPP
