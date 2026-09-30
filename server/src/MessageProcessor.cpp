#include "MessageProcessor.hpp"
#include "ClientConnection.hpp"
#include "ClientManager.hpp"
#include "LobbyManager.hpp"
#include "GameManager.hpp"
#include "UserSession.hpp"
#include "Constants.hpp"
#include "Logger.hpp"
#include "Utils.hpp"

#include <vector>
#include <string>
#include <memory>
#include <algorithm>

using std::string;
using std::shared_ptr;
using std::vector;

namespace {
bool validField(const string& value, size_t limit) {
    return !value.empty() && value.size() <= limit && value == trim(value) &&
        std::all_of(value.begin(), value.end(), [](unsigned char c) {
            return c >= 32 && c <= 126 && c != '[' && c != ']' && c != ',';
        });
}
}

string MessageProcessor::processMessage(const string& opcode,
                                        const string& message,
                                        shared_ptr<ClientConnection>& client,
                                        ClientManager& clientManager,
                                        LobbyManager& lobbyManager) {
    const string& op = opcode;
    if (std::any_of(message.begin(), message.end(), [](unsigned char c) { return c < 32 || c == 127; }))
        return generateNegativeResponse(op, INVALID_MESSAGE_FORMAT);

    if ((op == OPCODE_LOBBY_LIST || op == OPCODE_JOIN || op == OPCODE_LEAVE) &&
        !client->allowLobbyAction())
        return generateNegativeResponse(op, "RATE_LIMITED");

    if (op == OPCODE_REGISTER) return processRegister(op, message, client, clientManager);
    if (op == OPCODE_LOGIN) return processLogin(op, message, client, clientManager, lobbyManager);
    if (op == OPCODE_LOBBY_LIST) return processLobbyList(op, message, client, lobbyManager);
    if (op == OPCODE_JOIN) return processJoinLobby(op, message, client, clientManager, lobbyManager);
    if (op == OPCODE_LEAVE) return processLeaveLobby(op, message, client, clientManager, lobbyManager);
    if (op == OPCODE_GAME) return processGameAction(op, message, client, clientManager, lobbyManager);
    if (op == OPCODE_PING) return processPing(op, message, client);

    Logger::instance().warn("Unknown opcode: " + op);
    return generateNegativeResponse(op, UNKNOWN_OPCODE);
}

// ============================================================================
// 00 — REGISTER
// ============================================================================
string MessageProcessor::processRegister(const string& opcode,
                                         const string& message,
                                         shared_ptr<ClientConnection>& client,
                                         ClientManager& clientManager) {
    if (!client->getSession().expired()) return generateNegativeResponse(opcode, USER_ALREADY_LOGGED_IN);
    Logger::instance().info("Processing REGISTER message");

    auto parts = splitMessage(message, MESSAGE_DELIMITER);
    if (parts.size() != 3 || !validField(parts[0], 32) ||
        !validField(parts[1], 128) || !validField(parts[2], 64)) {
        Logger::instance().warn("Invalid REGISTER format");
        return generateNegativeResponse(opcode, INVALID_MESSAGE_FORMAT);
    }

    const string& login = parts[0];
    const string& password = parts[1];
    const string& name = parts[2];

    Logger::instance().info("Register request: " + login + " (" + name + ")");
    return clientManager.registerUser(opcode, login, password, name, *client);
}

// ============================================================================
// 01 — LOGIN
// ============================================================================
string MessageProcessor::processLogin(const string& opcode,
                                      const string& message,
                                      shared_ptr<ClientConnection>& client,
                                      ClientManager& clientManager,
                                      LobbyManager& lobbyManager) {
    auto parts = splitMessage(message, MESSAGE_DELIMITER);
    if (parts.size() != 2 || !validField(parts[0], 32) || !validField(parts[1], 128)) {
        Logger::instance().warn("Invalid LOGIN format");
        return generateNegativeResponse(opcode, INVALID_MESSAGE_FORMAT);
    }

    const string& login = parts[0];
    const string& password = parts[1];

    Logger::instance().info("Login request: " + login);
    return clientManager.loginUser(opcode, login, password, client, lobbyManager);
}


// ============================================================================
// 02 — LOBBY LIST
// ============================================================================
string MessageProcessor::processLobbyList(const string& opcode,
                                          const string& message,
                                          shared_ptr<ClientConnection>& client,
                                          LobbyManager& lobbyManager) {
    if (!message.empty()) return generateNegativeResponse(opcode, INVALID_MESSAGE_FORMAT);

    if (!ensureAuthorized(client, opcode)) {
        return generateNegativeResponse(opcode, UNAUTHORIZED);
    }

    string lobbyList = lobbyManager.toString();

    return generatePositiveResponse(opcode, lobbyList);
}


// ============================================================================
// 03 — JOIN LOBBY
// ============================================================================
string MessageProcessor::processJoinLobby(const string& opcode,
                                          const string& message,
                                          shared_ptr<ClientConnection>& client,
                                          ClientManager& clientManager,
                                          LobbyManager& lobbyManager)
{
    auto parts = splitMessage(message, MESSAGE_DELIMITER);
    if (parts.size() != 1 || !validField(parts[0], 16)) {
        Logger::instance().warn("Invalid JOIN_LOBBY format: " + message);
        return generateNegativeResponse(opcode, INVALID_MESSAGE_FORMAT);
    }

    if (!ensureAuthorized(client, opcode)) {
        Logger::instance().warn("Unauthorized JOIN_LOBBY attempt");
        return generateNegativeResponse(opcode, UNAUTHORIZED);
    }

    const string& lobbyName = parts[0];
    Logger::instance().info("Join lobby request for: " + lobbyName);

    auto session = client->getSession().lock();
    if (!session) {
        Logger::instance().warn("Join lobby failed — weak session expired");
        return generateNegativeResponse(opcode, SESSION_EXPIRED);
    }

    string result = lobbyManager.addPlayerToLobby(opcode, lobbyName, session, clientManager);

    if (result == generatePositiveResponse(opcode, JOIN_OK)) {
        Logger::instance().info("Player joined lobby successfully, broadcasting new lobby list...");
        client->queueMessage(result);
        if (auto lobby = lobbyManager.findLobbyByPlayer(session)) {
            for (const auto& weakPlayer : lobby->getPlayers()) {
                if (auto player = weakPlayer.lock())
                    clientManager.sendRoomState(player, lobby);
            }
        }
        clientManager.broadcastLobbyList(lobbyManager);
        return "";
    }

    return result;
}

// ============================================================================
// 04 — LEAVE LOBBY
// ============================================================================
string MessageProcessor::processLeaveLobby(const string& opcode,
                                           const string& message,
                                           shared_ptr<ClientConnection>& client,
                                           ClientManager& clientManager,
                                           LobbyManager& lobbyManager) {
    auto parts = splitMessage(message, MESSAGE_DELIMITER);
    if (parts.size() != 1 || !validField(parts[0], 16)) {
        Logger::instance().warn("Invalid LEAVE_LOBBY format: " + message);
        return generateNegativeResponse(opcode, INVALID_MESSAGE_FORMAT);
    }

    if (!ensureAuthorized(client, opcode)) {
        Logger::instance().warn("Unauthorized LEAVE_LOBBY attempt");
        return generateNegativeResponse(opcode, UNAUTHORIZED);
    }

    const string& lobbyName = parts[0];
    auto session = client->getSession().lock();
    if (!session) {
        Logger::instance().warn("Leave lobby failed — weak session expired");
        return generateNegativeResponse(opcode, SESSION_EXPIRED);
    }

    string result = lobbyManager.removePlayerFromLobby(opcode, lobbyName, session);

    if (result == generatePositiveResponse(opcode, LEAVE_OK)) {
        Logger::instance().info("Player left lobby successfully, broadcasting new lobby list...");
        clientManager.broadcastLobbyList(lobbyManager);
    }
    return result;
}
// ============================================================================
// 05 — GAME ACTION
// ============================================================================
string MessageProcessor::processGameAction(const string& opcode,
                                           const string& message,
                                           shared_ptr<ClientConnection>& client,
                                           ClientManager& clientManager,
                                           LobbyManager& lobbyManager)
{
    if (!ensureAuthorized(client, opcode)) {
        return generateNegativeResponse(opcode, UNAUTHORIZED);
    }

    auto parts = splitMessage(message, MESSAGE_DELIMITER);
    if (parts.empty()) {
        return generateNegativeResponse(opcode, INVALID_MESSAGE_FORMAT);
    }

    const string& subtype = parts[0];
    Logger::instance().info("Processing GAME_ACTION subtype: " + subtype);

    if (subtype == GAME_ACTION_READY) {
        return GameManager::handlePlayerReady(opcode, client, clientManager, lobbyManager, parts);
    }

    if (subtype == GAME_ACTION_MOVE) {
        return GameManager::handleGameMove(opcode, client, clientManager, lobbyManager, parts);
    }

    Logger::instance().warn("Unknown GAME_ACTION subtype: " + subtype);
    return generateNegativeResponse(opcode, UNKNOWN_GAME_SUBTYPE);
}


// ============================================================================
// 06 — PING
// ============================================================================
string MessageProcessor::processPing(const string& opcode,
                                     const string& message,
                                     shared_ptr<ClientConnection>& client)
{
    if (message != PING_CMD) {
        Logger::instance().warn("Invalid PING format: " + message);
        return generateNegativeResponse(opcode, INVALID_PING_FORMAT);
    }

    (void)client; // Activity is recorded once by the frame dispatcher.

    return generatePositiveResponse(opcode, PONG_CMD);
}




bool MessageProcessor::ensureAuthorized(shared_ptr<ClientConnection>& client, const string& opcode) {
    auto session = client->getSession().lock();
    if (!session) {
        Logger::instance().warn("Unauthorized request (no session) for opcode " + opcode);
        return false;
    }

    auto user = session->getUser();
    if (!user || !user->isOnline() || session->getState() != ConnectionState::ONLINE ||
        session->getClient().lock() != client) {
        Logger::instance().warn("Unauthorized request (no active user) for opcode " + opcode);
        return false;
    }

    return true;
}

