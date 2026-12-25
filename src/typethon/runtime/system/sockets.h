#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sys/socket.h>

static void tt_sock_nonblock(int fd) {
    fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK);
    fcntl(fd, F_SETFD, FD_CLOEXEC);
}

static int tt_sock_address(void *address, char *host, size_t size) {
    struct sockaddr *any = address;
    host[0] = 0;
    if (any->sa_family == AF_INET) {
        struct sockaddr_in *a = address;
        inet_ntop(AF_INET, &a->sin_addr, host, (socklen_t)size);
        return ntohs(a->sin_port);
    }
    if (any->sa_family == AF_INET6) {
        struct sockaddr_in6 *a = address;
        inet_ntop(AF_INET6, &a->sin6_addr, host, (socklen_t)size);
        return ntohs(a->sin6_port);
    }
    return 0;
}

static void tt_sock_allow(int fd, int level, int option) {
    int yes = 1;
    setsockopt(fd, level, option, &yes, sizeof yes);
}

static bool tt_sock_port_refused(int64_t port, int line) {
    if (port >= 0 && port <= 65535) return false;
    tt_raise(TT_OVERFLOW_ERROR, "bind(): port must be 0-65535.", line);
    return true;
}

static tt_str tt_sock_name(const char *host) { return tt_str_new(host, (int64_t)strlen(host)); }
