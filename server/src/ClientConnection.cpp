#include "ClientConnection.hpp"
#include "UserSession.hpp"

#include <unistd.h>
#include <algorithm>

namespace {
constexpr size_t MAX_QUEUED_OUTPUT = 256 * 1024;
}

ClientConnection::ClientConnection(int socket, const string& address)
    : client_socket(socket), addr(address),
      acceptedAt(std::chrono::steady_clock::now()),
      outputProgressAt(acceptedAt) {}

ClientConnection::~ClientConnection() {
    closeSocket();
}

int ClientConnection::getClientSocket() const {
    return client_socket;
}

void ClientConnection::closeSocket() noexcept {
    if (client_socket < 0) {
        return;
    }

    const int socket = client_socket;
    client_socket = -1;
    ::close(socket);
}

const string& ClientConnection::getAddr() const {
    return addr;
}

void ClientConnection::setSession(const shared_ptr<UserSession>& newSession) {
    session = newSession;
}

weak_ptr<UserSession> ClientConnection::getSession() const {
    return session;
}

bool ClientConnection::queueMessage(const string& message) {
    if (client_socket < 0 || remove || message.empty()) return client_socket >= 0 && !remove;
    const size_t pending = pendingOutput();
    if (message.size() > MAX_QUEUED_OUTPUT - pending) {
        remove = true;
        return false;
    }
    if (sent != 0) {
        if (lobbyListOffset != string::npos)
            lobbyListOffset = sent <= lobbyListOffset ? lobbyListOffset - sent : string::npos;
        output.erase(0, sent);
        sent = 0;
    }
    if (pending == 0) outputProgressAt = std::chrono::steady_clock::now();
    output += message;
    return true;
}

bool ClientConnection::queueLobbyList(const string& message) {
    if (client_socket < 0 || remove || message.empty()) return client_socket >= 0 && !remove;
    const bool hadPendingOutput = pendingOutput() != 0;
    const auto progressAt = outputProgressAt;
    // Never replace bytes from a frame that has already started sending.
    if (lobbyListOffset != string::npos && sent <= lobbyListOffset &&
        lobbyListOffset + lobbyListLength <= output.size())
        output.erase(lobbyListOffset, lobbyListLength);
    lobbyListOffset = string::npos;
    if (!queueMessage(message)) return false;
    if (hadPendingOutput) outputProgressAt = progressAt;
    lobbyListOffset = output.size() - message.size();
    lobbyListLength = message.size();
    return true;
}

bool ClientConnection::allowLobbyAction() {
    const auto now = std::chrono::steady_clock::now();
    lobbyTokens = std::min(12.0, lobbyTokens +
        std::chrono::duration<double>(now - lobbyRateUpdated).count() * 12.0);
    lobbyRateUpdated = now;
    if (lobbyTokens < 1) return false;
    lobbyTokens -= 1;
    return true;
}

size_t ClientConnection::pendingOutput() const {
    return output.size() - sent;
}

void ClientConnection::clearOutput() {
    output.clear();
    sent = 0;
    lobbyListOffset = string::npos;
}
