#include <arpa/inet.h>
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
