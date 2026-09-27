#include "UserSession.hpp"
#include "Lobby.hpp"
#include <sstream>

UserSession::UserSession(const shared_ptr<User>& user)
    : user(user),
      lastSeen(std::chrono::steady_clock::now())
{
}

shared_ptr<User> UserSession::getUser() const {
    return user;
}

void UserSession::setClient(const shared_ptr<ClientConnection>& newClient) {
    client = newClient;
}

weak_ptr<ClientConnection> UserSession::getClient() const {
    return client;
}

void UserSession::setLobby(const shared_ptr<Lobby>& newLobby) {
    lobby = newLobby;
}

weak_ptr<Lobby> UserSession::getLobby() const {
    return lobby;
}

void UserSession::updateLastSeen() {
    lastSeen = std::chrono::steady_clock::now();
}

bool UserSession::isInactiveFor(std::chrono::seconds timeout) const {
    return (std::chrono::steady_clock::now() - lastSeen) > timeout;
}

ConnectionState UserSession::getState() const {
    return state;
}

void UserSession::setState(ConnectionState newState) {
    state = newState;
}

void UserSession::markShortLoss() {
    state = ConnectionState::SHORT_LOSS;
    disconnectSince = std::chrono::steady_clock::now();
}

void UserSession::markLongLoss() {
    state = ConnectionState::LONG_LOSS;
}

void UserSession::markDisconnectedFinal() {
    state = ConnectionState::DISCONNECTED;
}

void UserSession::resetOnReconnect() {
    state = ConnectionState::ONLINE;
    lastSeen = std::chrono::steady_clock::now();
}

std::chrono::steady_clock::time_point UserSession::getDisconnectSince() const {
    return disconnectSince;
}

string UserSession::toString() const {
    std::ostringstream out;

    out << "[user=";
    if (user)
        out << user->getLogin();
    else
        out << "<null>";

    out << ";connected=" << (!client.expired() ? "1" : "0");

    out << ";state=";
    switch (state) {
        case ConnectionState::ONLINE: out << "ONLINE"; break;
        case ConnectionState::SHORT_LOSS: out << "SHORT_LOSS"; break;
        case ConnectionState::LONG_LOSS: out << "LONG_LOSS"; break;
        case ConnectionState::DISCONNECTED: out << "DISCONNECTED"; break;
    }

    out << "]";
    return out.str();
}
