#ifndef SERVER_LOBBY_HPP
#define SERVER_LOBBY_HPP

#include <list>
#include <mutex>
#include <string>
#include <memory>
#include <unordered_set>

#include "UserSession.hpp"

using std::string;
using std::list;
using std::shared_ptr;
using std::weak_ptr;
using std::mutex;

class TicTacToeGame;
class ClientManager;
class LobbyManager;

/**
 * @brief Represents the current lifecycle state of a lobby.
 */
enum class LobbyState {
    WAITING,   ///< Waiting for players or ready state
    IN_GAME    ///< Game is currently running
};

/**
 * @brief Represents a game lobby containing players and an optional game instance.
 *
 * A lobby manages player membership, readiness state, and the lifecycle
 * of a TicTacToe game instance. Thread safety is ensured internally.
 */
class Lobby : public std::enable_shared_from_this<Lobby> {
private:
    static int nextIndex;               ///< Global lobby index counter
    int index;                          ///< Unique lobby identifier
    string name;                        ///< Lobby name
    const int capacity = 2;             ///< Maximum number of players

    list<weak_ptr<UserSession>> players; ///< Players currently in the lobby
    shared_ptr<TicTacToeGame> game;      ///< Active game instance (if any)
    mutable mutex lobbyMutex;            ///< Synchronization guard

    LobbyState state = LobbyState::WAITING; ///< Current lobby state
    std::unordered_set<string> readyPlayers; ///< Set of ready player logins

public:
    /**
     * @brief Constructs a lobby with an auto-generated name.
     */
    Lobby();

    /**
     * @brief Constructs a lobby with a custom name.
     * @param name Lobby name.
     */
    explicit Lobby(const string& name);

    /**
     * @brief Returns lobby index.
     * @return Lobby index.
     */
    int getIndex() const;

    /**
     * @brief Returns lobby name.
     * @return Lobby name.
     */
    string getName() const;

    /**
     * @brief Returns lobby capacity.
     * @return Maximum number of players.
     */
    int getCapacity() const;

    /**
     * @brief Returns number of currently connected players.
     * @return Player count.
     */
    int getPlayerCount() const;

    /**
     * @brief Adds a player session to the lobby.
     * @param session Player session to add.
     * @return True if player was added successfully.
     */
    bool addPlayer(const shared_ptr<UserSession>& session);

    /**
     * @brief Removes a player session from the lobby.
     * @param session Player session to remove.
     */
    void removePlayer(const shared_ptr<UserSession>& session);

    /**
     * @brief Checks whether the lobby is full.
     * @return True if lobby capacity is reached.
     */
    bool isFull() const;

    /**
     * @brief Starts a new game if lobby conditions are met.
     * @param clientManager Client manager instance.
     */
    void startGame(ClientManager& clientManager);

    /**
     * @brief Resets current game and returns lobby to waiting state.
     */
    void resetGame();

    /**
     * @brief Returns human-readable lobby state for debugging.
     * @return String representation of the lobby.
     */
    string toString() const;

    /**
     * @brief Returns list of players in the lobby.
     * @return List of weak pointers to user sessions.
     */
    list<weak_ptr<UserSession>> getPlayers() const;

    /**
     * @brief Returns active game instance.
     * @return Shared pointer to the game or nullptr.
     */
    shared_ptr<TicTacToeGame> getGame() const;

    /**
     * @brief Marks a player as ready.
     * @param login Player login.
     */
    void markReady(const string& login);

    /**
     * @brief Checks whether a player is marked as ready.
     * @param login Player login.
     * @return True if player is ready.
     */
    bool isReady(const string& login) const;

    /**
     * @brief Checks whether all players are ready.
     * @return True if all players are ready.
     */
    bool allReady() const;

    /**
     * @brief Clears readiness state for all players.
     */
    void clearReady();

    /**
     * @brief Returns current lobby state.
     * @return Lobby state.
     */
    LobbyState getState() const;

    /**
     * @brief Sets lobby state.
     * @param s New lobby state.
     */
    void setState(LobbyState s);

    /**
     * @brief Checks whether the game should start.
     * @return True if start conditions are met.
     */
    bool shouldStartGame() const;

    /**
     * @brief Pauses the game due to a disconnected player.
     * @param disconnected Disconnected player session.
     */
    void pauseGameForDisconnectedPlayer(const shared_ptr<UserSession>& disconnected);

    /**
     * @brief Resumes the game if all players are online.
     */
    void resumeGameIfPossible();

    /**
     * @brief Checks whether the lobby contains disconnected players.
     * @return True if any player is offline.
     */
    bool hasDisconnectedPlayers() const;
};

#endif // SERVER_LOBBY_HPP
