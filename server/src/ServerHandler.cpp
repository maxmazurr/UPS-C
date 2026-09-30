#include "ServerHandler.hpp"

#include "ClientConnection.hpp"
#include "ClientManager.hpp"
#include "Constants.hpp"
#include "Logger.hpp"
#include "LobbyManager.hpp"
#include "MessageProcessor.hpp"
#include "TicTacToeGame.hpp"
#include "UserSession.hpp"
#include "Utils.hpp"

#include <algorithm>
#include <array>
#include <cerrno>
#include <chrono>
#include <csignal>
#include <cstring>
#include <fcntl.h>
#include <poll.h>
#include <string>
#include <system_error>
#include <arpa/inet.h>
#include <netinet/in.h>
#include <sys/socket.h>
#include <unistd.h>
#include <vector>

namespace {
volatile sig_atomic_t stopRequested = 0;
constexpr size_t MAX_READ_PER_TURN = 64 * 1024;
constexpr size_t MAX_WRITE_PER_TURN = 64 * 1024;
constexpr size_t MAX_FRAMES_PER_TURN = 64;
constexpr size_t MAX_ACCEPTS_PER_TURN = 16;
constexpr size_t MAX_BUFFERED_INPUT = 64 * 1024;
constexpr auto POLL_INTERVAL = std::chrono::milliseconds(250);
constexpr auto AUTH_TIMEOUT = std::chrono::seconds(30);
constexpr auto PARTIAL_FRAME_TIMEOUT = std::chrono::seconds(10);
constexpr auto OUTPUT_TIMEOUT = std::chrono::seconds(30);
constexpr int CLIENT_SEND_BUFFER = 16 * 1024;

void requestStop(int) { stopRequested = 1; }

bool setNonblocking(int fd) {
    int flags = fcntl(fd, F_GETFL, 0);
    return flags >= 0 && fcntl(fd, F_SETFL, flags | O_NONBLOCK) == 0;
}

bool processFrames(std::shared_ptr<ClientConnection> client,
                   const std::shared_ptr<ClientManager>& clientManager,
                   LobbyManager& lobbyManager,
                   size_t& frames) {
    while (!client->remove && frames < MAX_FRAMES_PER_TURN) {
        const size_t magicBytes = std::min(client->input.size(), static_cast<size_t>(VALID_HEADER_LENGTH));
        if (magicBytes && client->input.compare(0, magicBytes, VALID_HEADER, magicBytes) != 0) {
            Logger::instance().warn("Invalid header from " + client->getAddr());
            client->remove = true;
            return false;
        }
        for (size_t i = OPCODE_OFFSET; i < std::min(client->input.size(), static_cast<size_t>(DATA_LENGTH_OFFSET)); ++i) {
            if (client->input[i] < '0' || client->input[i] > '9') {
                client->remove = true;
                return false;
            }
        }
        if (client->input.size() > static_cast<size_t>(DATA_LENGTH_OFFSET)) {
            const size_t availableDigits = std::min<size_t>(4, client->input.size() - DATA_LENGTH_OFFSET);
            for (size_t i = 0; i < availableDigits; ++i) {
                const unsigned char c = static_cast<unsigned char>(client->input[DATA_LENGTH_OFFSET + i]);
                if (c < '0' || c > '9') {
                    Logger::instance().warn("Invalid length field from " + client->getAddr());
                    client->remove = true;
                    return false;
                }
            }
        }
        if (client->input.size() < static_cast<size_t>(HEADER_SIZE)) break;
        const size_t lengthOffset = DATA_LENGTH_OFFSET;
        size_t payloadSize = 0;
        for (size_t i = 0; i < 4; ++i) {
            const unsigned char c = static_cast<unsigned char>(client->input[lengthOffset + i]);
            payloadSize = payloadSize * 10 + (c - '0');
        }
        const size_t frameSize = static_cast<size_t>(HEADER_SIZE) + payloadSize;
        if (client->input.size() < frameSize) break;

        const std::string opcode = client->input.substr(OPCODE_OFFSET, 2);
        const std::string payload = client->input.substr(HEADER_SIZE, payloadSize);
        std::string response = MessageProcessor::processMessage(
            opcode, payload, client, *clientManager, lobbyManager);
        if (opcode == OPCODE_LOBBY_LIST && response.compare(HEADER_SIZE, 7, "1;MENU[") == 0)
            client->queueLobbyList(response);
        else if (!response.empty()) client->queueMessage(response);
        client->input.erase(0, frameSize);
        ++frames;
        const bool rejected = response.size() > static_cast<size_t>(HEADER_SIZE) &&
                              response.compare(HEADER_SIZE, 2, "0;") == 0;
        if (rejected && ++client->invalidMessages >= 3) {
            // Drain the final error response, then close without executing pipelined commands.
            client->readClosed = true;
            client->input.clear();
        } else if (!rejected) {
            if (auto session = client->getSession().lock()) session->updateLastSeen();
        }
        if (client->input.empty()) client->frameStartedAt = {};
        else client->frameStartedAt = std::chrono::steady_clock::now();
    }
    return !client->remove;
}

bool bufferedFrameReady(const std::shared_ptr<ClientConnection>& client) {
    if (client->input.size() < static_cast<size_t>(HEADER_SIZE)) return false;
    if (client->input.compare(0, VALID_HEADER_LENGTH, VALID_HEADER, VALID_HEADER_LENGTH) != 0)
        return true;
    size_t payloadSize = 0;
    for (size_t i = 0; i < 4; ++i) {
        const unsigned char c = static_cast<unsigned char>(client->input[DATA_LENGTH_OFFSET + i]);
        if (c < '0' || c > '9') return true;
        payloadSize = payloadSize * 10 + (c - '0');
    }
    return client->input.size() >= static_cast<size_t>(HEADER_SIZE) + payloadSize;
}

void cleanup(const std::shared_ptr<ClientManager>& clientManager,
             LobbyManager& lobbyManager) {
    for (const auto& client : clientManager->getClientsSnapshot()) {
        if (!client->remove) continue;
        client->closeSocket();
        if (!client->disconnectNotified) {
            client->disconnectNotified = true;
            try { clientManager->onClientDisconnect(client, lobbyManager); }
            catch (const std::exception& e) {
                Logger::instance().warn("Client disconnect cleanup failed: " + std::string(e.what()));
            }
        }
        clientManager->removeClient(client);
    }
}

bool flushOutput(const std::shared_ptr<ClientConnection>& client) {
    size_t writtenThisTurn = 0;
    while (client->pendingOutput() && writtenThisTurn < MAX_WRITE_PER_TURN) {
        const size_t count = std::min(client->pendingOutput(), MAX_WRITE_PER_TURN - writtenThisTurn);
        ssize_t written = ::send(client->getClientSocket(), client->output.data() + client->sent,
                                 count, MSG_NOSIGNAL);
        if (written > 0) {
            client->sent += static_cast<size_t>(written);
            writtenThisTurn += static_cast<size_t>(written);
            client->outputProgressAt = std::chrono::steady_clock::now();
            if (client->sent == client->output.size()) {
                client->clearOutput();
            }
        } else if (written < 0 && errno == EINTR) {
            continue;
        } else if (written < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) {
            break;
        } else {
            client->remove = true;
            return false;
        }
    }
    return !client->remove;
}

} // namespace

void runServer(int listener, size_t maxConnections,
               const std::shared_ptr<ClientManager>& clientManager,
               LobbyManager& lobbyManager) {
    stopRequested = 0;
    std::signal(SIGINT, requestStop);
    std::signal(SIGTERM, requestStop);
    auto nextTimeoutCheck = std::chrono::steady_clock::now();
    auto acceptRetryAt = nextTimeoutCheck;
    while (!stopRequested) {
        cleanup(clientManager, lobbyManager);
        auto clients = clientManager->getClientsSnapshot();
        bool bufferedWork = false;
        std::vector<pollfd> descriptors;
        std::vector<std::shared_ptr<ClientConnection>> snapshot;
        const bool accepting = std::chrono::steady_clock::now() >= acceptRetryAt;
        descriptors.push_back({accepting ? listener : -1, POLLIN, 0});
        for (const auto& client : clients) {
            if (client->remove || client->getClientSocket() < 0) continue;
            if (bufferedFrameReady(client)) {
                size_t frames = 0;
                processFrames(client, clientManager, lobbyManager, frames);
                bufferedWork = bufferedWork || bufferedFrameReady(client);
                if (client->readClosed && !client->input.empty() && !bufferedFrameReady(client))
                    client->remove = true;
            }
            if (client->remove) continue;
            const short readEvents = client->readClosed || bufferedFrameReady(client) ? 0 : POLLIN;
            descriptors.push_back({client->getClientSocket(),
                                   static_cast<short>(readEvents | (client->pendingOutput() ? POLLOUT : 0)), 0});
            snapshot.push_back(client);
        }
        int result;
        do { result = poll(descriptors.data(), descriptors.size(), bufferedWork ? 0 : POLL_INTERVAL.count()); }
        while (result < 0 && errno == EINTR && !stopRequested);
        if (result < 0 && errno != EINTR) {
            throw std::system_error(errno, std::generic_category(), "poll");
        }
        if (descriptors[0].revents & (POLLERR | POLLNVAL)) {
            throw std::runtime_error("Listener poll error");
        }

        for (size_t i = 0; i < snapshot.size(); ++i) {
            auto& client = snapshot[i];
            if (client->remove) continue;
            const short events = descriptors[i + 1].revents;
            if (events & (POLLERR | POLLNVAL)) { client->remove = true; continue; }
            size_t bytesRead = 0, frames = 0;
            if (events & (POLLIN | POLLHUP)) {
                std::array<char, 8192> chunk{};
                while (bytesRead < MAX_READ_PER_TURN && frames < MAX_FRAMES_PER_TURN && !client->readClosed) {
                    const size_t available = std::min(chunk.size(), MAX_READ_PER_TURN - bytesRead);
                    const ssize_t count = recv(client->getClientSocket(), chunk.data(), available, 0);
                    if (count > 0) {
                        if (client->input.size() + static_cast<size_t>(count) > MAX_BUFFERED_INPUT) {
                            client->remove = true; break;
                        }
                        const bool noPendingFrame = client->input.empty();
                        client->input.append(chunk.data(), static_cast<size_t>(count));
                        if (noPendingFrame)
                            client->frameStartedAt = std::chrono::steady_clock::now();
                        bytesRead += static_cast<size_t>(count);
                        if (!processFrames(client, clientManager, lobbyManager, frames)) break;
                        continue;
                    }
                    if (count == 0) { client->readClosed = true; break; }
                    if (errno == EINTR) continue;
                    if (errno == EAGAIN || errno == EWOULDBLOCK) break;
                    client->remove = true;
                    break;
                }
                if (client->readClosed && !client->input.empty() && !bufferedFrameReady(client))
                    client->remove = true;
            }
            if (!client->remove && (events & POLLOUT || client->pendingOutput())) flushOutput(client);
            if (events & POLLHUP) {
                // recv above drains available data through EOF before removal.
                if (client->readClosed && client->input.empty() && client->pendingOutput() == 0)
                    client->remove = true;
            }
            if (client->readClosed && client->input.empty() && client->pendingOutput() == 0)
                client->remove = true;
        }

        if (!stopRequested && (descriptors[0].revents & POLLIN)) {
            for (size_t accepted = 0; accepted < MAX_ACCEPTS_PER_TURN; ++accepted) {
                sockaddr_in addr{};
                socklen_t length = sizeof(addr);
                int fd = accept(listener, reinterpret_cast<sockaddr*>(&addr), &length);
                if (fd < 0) {
                    if (errno == EINTR || errno == ECONNABORTED) continue;
                    if (errno == EAGAIN || errno == EWOULDBLOCK) break;
                    if (errno == EMFILE || errno == ENFILE || errno == ENOBUFS || errno == ENOMEM) {
                        // Keep serving existing clients while resources recover.
                        acceptRetryAt = std::chrono::steady_clock::now() + std::chrono::seconds(1);
                        break;
                    }
                    // Fatal resource errors must not spin on a readable listener.
                    throw std::system_error(errno, std::generic_category(), "accept");
                }
                if (clientManager->getClientsSnapshot().size() >= maxConnections || !setNonblocking(fd)) {
                    close(fd);
                    continue;
                }
                if (setsockopt(fd, SOL_SOCKET, SO_SNDBUF, &CLIENT_SEND_BUFFER,
                               sizeof(CLIENT_SEND_BUFFER)) < 0) {
                    close(fd);
                    continue;
                }
                char address[INET_ADDRSTRLEN]{};
                inet_ntop(AF_INET, &addr.sin_addr, address, sizeof(address));
                clientManager->addClient(fd, address);
            }
        }

        const auto now = std::chrono::steady_clock::now();
        for (const auto& client : clientManager->getClientsSnapshot()) {
            if (client->remove) continue;
            if (client->getSession().expired() && now - client->acceptedAt >= AUTH_TIMEOUT)
                client->remove = true;
            if (client->frameStartedAt.time_since_epoch().count() != 0 &&
                now - client->frameStartedAt >= PARTIAL_FRAME_TIMEOUT) client->remove = true;
            if (client->pendingOutput() && now - client->outputProgressAt >= OUTPUT_TIMEOUT)
                client->remove = true;
            if (!client->remove && client->input.size() >= static_cast<size_t>(HEADER_SIZE)) {
                size_t frames = 0;
                processFrames(client, clientManager, lobbyManager, frames);
            }
        }
        if (now >= nextTimeoutCheck) {
            clientManager->checkSessionTimeouts(lobbyManager);
            nextTimeoutCheck = now + std::chrono::seconds(1);
        }
        cleanup(clientManager, lobbyManager);
        lobbyManager.tick(*clientManager);
        clientManager->flushLobbyList(lobbyManager);
    }
    for (const auto& client : clientManager->getClientsSnapshot()) client->remove = true;
    cleanup(clientManager, lobbyManager);
}
