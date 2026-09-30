#include "ClientConnection.hpp"
#include <cassert>
#include <sys/socket.h>
#include <unistd.h>

int main() {
    int sockets[2];
    assert(socketpair(AF_UNIX, SOCK_STREAM, 0, sockets) == 0);
    ClientConnection client(sockets[0], "local");
    close(sockets[1]);
    assert(client.queueMessage("ACK"));
    for (int i = 0; i < 1000; ++i)
        assert(client.queueLobbyList(std::string(9000, 'a')));
    assert(client.pendingOutput() == 9003 && !client.remove);
    assert(client.queueMessage("TURN"));
    assert(client.queueLobbyList("MENU"));
    assert(client.output == "ACKTURNMENU");

    client.sent = 9; // ACKTURN and the first two bytes of MENU are on the wire.
    assert(client.queueLobbyList("NEW"));
    assert(client.output == "NUNEW"); // finish the old frame before the new one
    assert(client.queueMessage("END"));
    assert(client.queueLobbyList("LATEST"));
    assert(client.output == "NUENDLATEST");
    client.clearOutput();
    assert(client.queueMessage("12345678901234567890"));
    assert(client.queueLobbyList("FRESH"));
    assert(client.output == "12345678901234567890FRESH");
    client.clearOutput();
    assert(client.queueLobbyList("OLD"));
    client.outputProgressAt -= std::chrono::seconds(29);
    const auto stalledSince = client.outputProgressAt;
    assert(client.queueLobbyList("NEW"));
    assert(client.outputProgressAt == stalledSince); // replacement is not network progress
    client.clearOutput();
    assert(!client.queueMessage(std::string(256 * 1024 + 1, 'x')));
    assert(client.remove);
}
