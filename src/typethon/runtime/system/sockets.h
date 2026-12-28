#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sys/socket.h>
#include <sys/time.h>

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

static TT_THREAD int tt_sock_unresolved;
static TT_THREAD int tt_sock_unknown;

static char *tt_sock_sought(tt_str *name, const char *call, int line) {
    char *whole = tt_known_cstr(name);
    if (whole == NULL)
        tt_raise_said(TT_TYPE_ERROR, line, "%s() argument 1 must be encoded string without null bytes, not str", call);
    return whole;
}

static const char *tt_sock_meant(const char *name) {
    return strcmp(name, "<broadcast>") == 0 ? "255.255.255.255" : name;
}

static tt_str tt_fs_sock_resolve(tt_str *name, int line) {
    char host[INET6_ADDRSTRLEN], *c = tt_sock_sought(name, "gethostbyname", line);
    if (!c) return tt_no_str();
    struct addrinfo wanted = {.ai_family = AF_INET}, *found = NULL;
    tt_sock_unresolved = TT_WAITED(getaddrinfo(tt_sock_meant(c), NULL, &wanted, &found));
    tt_free(c);
    if (tt_sock_unresolved) return tt_no_str();
    tt_sock_address(found->ai_addr, host, sizeof host);
    freeaddrinfo(found);
    return tt_outside_cstr(host, line);
}

#ifndef TT_GAI_ERROR
#define TT_GAI_ERROR TT_O_S_ERROR
#endif
#ifndef TT_HOST_ERROR
#define TT_HOST_ERROR TT_O_S_ERROR
#endif

static void tt_fs_sock_failure(int line) {
    int code = tt_sock_unresolved ? tt_sock_unresolved : tt_sock_unknown;
    tt_str why = tt_outside_said(tt_sock_unresolved ? gai_strerror(code) : hstrerror(code));
    tt_raise_numbered(tt_sock_unresolved ? TT_GAI_ERROR : TT_HOST_ERROR, code, why, line);
    tt_drop_str(&why);
}

static struct hostent *tt_sock_known_as(struct sockaddr *address) {
    if (address->sa_family == AF_INET) {
        struct sockaddr_in *four = (void *)address;
        return gethostbyaddr(&four->sin_addr, sizeof four->sin_addr, AF_INET);
    }
    struct sockaddr_in6 *six = (void *)address;
    return gethostbyaddr(&six->sin6_addr, sizeof six->sin6_addr, AF_INET6);
}

static void tt_sock_listed(tt_text *all, const void *list, int family) {
    for (const char *at = list; at; at += sizeof(char *)) {
        char *item, shown[INET6_ADDRSTRLEN] = {0};
        memcpy(&item, at, sizeof item);
        if (!item) return;
        if (family) inet_ntop(family, item, shown, sizeof shown);
        const char *text = family ? shown : item;
        tt_text_put(all, "\n", 1);
        tt_text_put(all, text, strlen(text));
    }
}

static tt_str tt_fs_sock_host(tt_str *name, bool by_address, int line) {
    char *c = tt_sock_sought(name, by_address ? "gethostbyaddr" : "gethostbyname_ex", line);
    if (!c) return tt_no_str();
    struct addrinfo wanted = {.ai_family = by_address ? AF_UNSPEC : AF_INET}, *found = NULL;
    struct hostent *host = NULL;
    tt_sock_unresolved = by_address || *c ? TT_WAITED(getaddrinfo(tt_sock_meant(c), NULL, &wanted, &found)) : 0;
    if (!tt_sock_unresolved) {
        host = by_address ? tt_sock_known_as(found->ai_addr) : gethostbyname(c);
        tt_sock_unknown = host ? 0 : h_errno;
        if (found) freeaddrinfo(found);
    }
    tt_free(c);
    if (!host) return tt_no_str();
    tt_text all = {0};
    tt_text_put(&all, host->h_name, strlen(host->h_name));
    tt_sock_listed(&all, host->h_aliases, 0);
    tt_text_put(&all, "\n", 1);
    tt_sock_listed(&all, host->h_addr_list, host->h_addrtype);
    return tt_outside_text(&all, line);
}

static bool tt_fs_sock_unknown(int line) {
    (void)line;
    return !tt_sock_unresolved;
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

static tt_bytes tt_fs_sock_pton(int family, tt_str *text, int line) {
    char packed[16] = {0}, *c = tt_path_cstr(text, line);
    if (!c) return tt_no_str();
    int known = inet_pton(family, c, packed);
    int err = errno;
    tt_free(c);
    if (known > 0) return tt_bytes_new(packed, family == AF_INET ? 4 : 16);
    if (known < 0) tt_raise_os(err, NULL, line);
    else tt_raise(TT_O_S_ERROR, "illegal IP address string passed to inet_pton", line);
    return tt_no_str();
}

static tt_str tt_fs_sock_ntop(int family, tt_bytes *packed, int line) {
    char host[INET6_ADDRSTRLEN];
    if (family != AF_INET && family != AF_INET6)
        tt_raise_said(TT_VALUE_ERROR, line, "unknown address family %d", family);
    else if (packed->len != (family == AF_INET ? 4 : 16))
        tt_raise(TT_VALUE_ERROR, "invalid length of packed IP address string", line);
    else if (inet_ntop(family, packed->ptr, host, sizeof host)) return tt_outside_cstr(host, line);
    else tt_raise_os(errno, NULL, line);
    return tt_no_str();
}

static double tt_sock_patience = -1;

static void tt_fs_sock_limit(double seconds, int line) {
    (void)line;
    tt_sock_patience = seconds;
}

static double tt_fs_sock_patience(double seconds, int line) {
    if (tt_seconds_refused(seconds, "Timeout value out of range", line)) return 0;
    return ceil(seconds * 1e9) / 1e9;
}

static double tt_fs_sock_timeout(int line) {
    (void)line;
    return tt_sock_patience;
}

static void tt_sock_wait(int fd, double seconds) {
    struct timeval most = {(time_t)seconds, (suseconds_t)((seconds - (double)(time_t)seconds) * 1e6)};
    if (seconds > 0 && most.tv_sec == 0 && most.tv_usec == 0) most.tv_usec = 1;
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &most, sizeof most);
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &most, sizeof most);
}

static bool tt_sock_spoiled(bool late, int line) {
    if (late) tt_raise(TT_O_S_ERROR, "cannot read from timed out object", line);
    return late;
}
