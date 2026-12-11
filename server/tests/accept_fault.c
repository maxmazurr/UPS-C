/* Test-only link-time wrapper (-Wl,--wrap=accept); production code has no hook.
 * accept(2): Linux reports an already-pending network error of the new
 * connection as an accept() error. The connection is consumed, no descriptor is
 * returned, and the application is expected to retry as after EAGAIN.
 * FAIL_ACCEPT_CALL=N turns the Nth successful accept into such an error. */
#include <errno.h>
#include <stdlib.h>
#include <sys/socket.h>
#include <unistd.h>

int __real_accept(int fd, struct sockaddr *address, socklen_t *length);
int __wrap_accept(int fd, struct sockaddr *address, socklen_t *length);

int __wrap_accept(int fd, struct sockaddr *address, socklen_t *length) {
    static int accepted;
    int client = __real_accept(fd, address, length);
    const char *failing = getenv("FAIL_ACCEPT_CALL");
    if (client >= 0 && failing && ++accepted == atoi(failing)) {
        close(client);
        errno = EHOSTUNREACH;
        return -1;
    }
    return client;
}
