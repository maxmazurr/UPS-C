#include "ClientConnection.hpp"
#include "UserSession.hpp"

#include <unistd.h>

ClientConnection::ClientConnection(int socket, const string& address)
    : client_socket(socket), addr(address) {}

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

void ClientConnection::setManager(const shared_ptr<ClientManager>& mgr) {
    manager = mgr;
}

weak_ptr<ClientManager> ClientConnection::getManager() const {
    return manager;
}
