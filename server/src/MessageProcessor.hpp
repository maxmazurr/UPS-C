#ifndef SERVER_MESSAGEPROCESSOR_HPP
#define SERVER_MESSAGEPROCESSOR_HPP

#include <string>
#include <memory>

using std::string;
using std::shared_ptr;

class ClientConnection;
class ClientManager;
class LobbyManager;
class UserSession;

/**
 * @brief Central dispatcher for processing incoming client messages.
 *
 * Interprets protocol opcodes and routes messages to
 * dedicated handlers (registration, login, lobby, game, ping).
 */
class MessageProcessor {
public:
    /**
     * @brief Processes a single client message and returns a response.
     *
     * @param opcode Two-character protocol operation code.
     * @param message Raw payload without protocol header.
     * @param client Client connection that sent the message.
     * @param clientManager Central client/user manager.
     * @param lobbyManager Lobby manager instance.
     * @return Response message to be sent back to the client.
     */
    static string processMessage(const string& opcode,
                                 const string& message,
                                 shared_ptr<ClientConnection>& client,
                                 ClientManager& clientManager,
                                 LobbyManager& lobbyManager);

private:
    /**
     * @brief Handles user registration request ("00").
     *
     * @param opcode Opcode ("00").
     * @param message Registration payload (e.g., login;password;name).
     * @param client Client connection that sent the request.
     * @param clientManager Central client/user manager.
     * @return Response message.
     */
    static string processRegister(const string& opcode,
                                  const string& message,
                                  shared_ptr<ClientConnection>& client,
                                  ClientManager& clientManager);

    /**
     * @brief Handles user login request ("01").
     *
     * @param opcode Opcode ("01").
     * @param message Login payload (e.g., login;password).
     * @param client Client connection that sent the request.
     * @param clientManager Central client/user manager.
     * @param lobbyManager Lobby manager (used for reconnect / lobby restore flow).
     * @return Response message.
     */
    static string processLogin(const string& opcode,
                               const string& message,
                               shared_ptr<ClientConnection>& client,
                               ClientManager& clientManager,
                               LobbyManager& lobbyManager);

    /**
     * @brief Handles lobby list request ("02").
     *
     * @param opcode Opcode ("02").
     * @param message Payload (unused).
     * @param client Client connection that sent the request.
     * @param lobbyManager Lobby manager instance.
     * @return Response message.
     */
    static string processLobbyList(const string& opcode,
                                   const string& message,
                                   shared_ptr<ClientConnection>& client,
                                   LobbyManager& lobbyManager);

    /**
     * @brief Handles request to join a lobby ("03").
     *
     * @param opcode Opcode ("03").
     * @param message Payload containing lobby name.
     * @param client Client connection that sent the request.
     * @param clientManager Central client/user manager (broadcast).
     * @param lobbyManager Lobby manager instance.
     * @return Response message.
     */
    static string processJoinLobby(const string& opcode,
                                   const string& message,
                                   shared_ptr<ClientConnection>& client,
                                   ClientManager& clientManager,
                                   LobbyManager& lobbyManager);

    /**
     * @brief Handles request to leave a lobby ("04").
     *
     * @param opcode Opcode ("04").
     * @param message Payload containing lobby name.
     * @param client Client connection that sent the request.
     * @param clientManager Central client/user manager (broadcast).
     * @param lobbyManager Lobby manager instance.
     * @return Response message.
     */
    static string processLeaveLobby(const string& opcode,
                                    const string& message,
                                    shared_ptr<ClientConnection>& client,
                                    ClientManager& clientManager,
                                    LobbyManager& lobbyManager);

    /**
     * @brief Handles in-game action request ("05").
     *
     * Dispatches game subtypes such as READY or MOVE.
     *
     * @param opcode Opcode ("05").
     * @param message Game payload (e.g., READY or MOVE;row;col).
     * @param client Client connection that sent the request.
     * @param clientManager Central client/user manager (broadcast).
     * @param lobbyManager Lobby manager (to resolve player's lobby).
     * @return Response message.
     */
    static string processGameAction(const string& opcode,
                                    const string& message,
                                    shared_ptr<ClientConnection>& client,
                                    ClientManager& clientManager,
                                    LobbyManager& lobbyManager);

    /**
     * @brief Handles ping request ("06").
     *
     * Updates last-seen timestamp and responds with pong.
     *
     * @param opcode Opcode ("06").
     * @param message Payload (expected PING).
     * @param client Client connection that sent the request.
     * @return Response message.
     */
    static string processPing(const string& opcode,
                              const string& message,
                              shared_ptr<ClientConnection>& client);

    /**
     * @brief Validates that the client has an active authenticated session.
     *
     * @param client Client connection to validate.
     * @param opcode Opcode used only for logging context.
     * @return True if client is authorized, false otherwise.
     */
    static bool ensureAuthorized(shared_ptr<ClientConnection>& client,
                                 const string& opcode);
};

#endif // SERVER_MESSAGEPROCESSOR_HPP
