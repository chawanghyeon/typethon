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


static int tt_sock_unresolved;

static tt_str tt_fs_sock_resolve(tt_str *name, int line) {
    char host[INET6_ADDRSTRLEN], *c = tt_path_cstr(name, line);
    if (!c) return tt_no_str();
    struct addrinfo wanted = {.ai_family = AF_INET}, *found = NULL;
    tt_sock_unresolved = getaddrinfo(c, NULL, &wanted, &found);
    tt_free(c);
    if (tt_sock_unresolved) return tt_no_str();
    tt_sock_address(found->ai_addr, host, sizeof host);
    freeaddrinfo(found);
    return tt_cstr_str(host);
}

static tt_str tt_fs_sock_failure(int line) {
    (void)line;
    char said[200];
    snprintf(said, sizeof said, "[Errno %d] %s", tt_sock_unresolved, gai_strerror(tt_sock_unresolved));
    return tt_cstr_str(said);
}

static struct hostent *tt_sock_known_as(struct sockaddr *address) {
    if (address->sa_family == AF_INET) {
        struct sockaddr_in *four = (void *)address;
        return gethostbyaddr(&four->sin_addr, sizeof four->sin_addr, AF_INET);
    }
    struct sockaddr_in6 *six = (void *)address;
    return gethostbyaddr(&six->sin6_addr, sizeof six->sin6_addr, AF_INET6);
}

static tt_str tt_fs_sock_names(tt_str *name, int line) {
    char *c = tt_path_cstr(name, line);
    if (!c) return tt_no_str();
    struct addrinfo wanted = {.ai_family = AF_UNSPEC}, *found = NULL;
    int unresolved = getaddrinfo(c, NULL, &wanted, &found);
    tt_free(c);
    if (unresolved) return tt_no_str();
    struct hostent *host = tt_sock_known_as(found->ai_addr);
    freeaddrinfo(found);
    if (!host) return tt_no_str();
    tt_text names = {0};
    tt_text_put(&names, host->h_name, strlen(host->h_name));
    for (const char *at = (const char *)host->h_aliases;; at += sizeof(char *)) {
        char *alias;
        memcpy(&alias, at, sizeof alias);
        if (!alias) break;
        tt_text_put(&names, "\n", 1);
        tt_text_put(&names, alias, strlen(alias));
    }
    return tt_text_str(&names);
}

static tt_bytes tt_fs_sock_aton(tt_str *text, int line) {
    struct in_addr packed = {0};
    char *c = tt_path_cstr(text, line);
    if (!c) return tt_no_str();
    int known = inet_aton(c, &packed);
    tt_free(c);
    if (known) return tt_bytes_new((const char *)&packed, sizeof packed);
    tt_raise(TT_O_S_ERROR, "illegal IP address string passed to inet_aton", line);
    return tt_no_str();
}

static tt_bytes tt_fs_sock_pton(int64_t family, tt_str *text, int line) {
    char packed[16] = {0}, *c = tt_path_cstr(text, line);
    if (!c) return tt_no_str();
    int known = inet_pton((int)family, c, packed);
    int err = errno;
    tt_free(c);
    if (known > 0) return tt_bytes_new(packed, family == AF_INET ? 4 : 16);
    if (known < 0) tt_raise_os(err, NULL, line);
    else tt_raise(TT_O_S_ERROR, "illegal IP address string passed to inet_pton", line);
    return tt_no_str();
}

static tt_str tt_fs_sock_ntop(int64_t family, tt_bytes *packed, int line) {
    char host[INET6_ADDRSTRLEN];
    if (inet_ntop((int)family, packed->ptr, host, sizeof host)) return tt_cstr_str(host);
    tt_raise_os(errno, NULL, line);
    return tt_no_str();
}
