#include <limits.h>
#include <sys/un.h>
#include <time.h>

#define TT_SOCKET_ROOM 8192
#define TT_SOCKET_AT_ONCE -2.0

enum { TT_SOCKET_UNKNOWN = -1, TT_SOCKET_LATE = -2, TT_SOCKET_STOPPED = -3 };

typedef struct {
    int fd, family, kind, proto, uses, busy;
    double limit;
    void *ctx, *ssl;
    struct sockaddr_storage seen;
} tt_socket;

typedef struct tt_socket_end {
    int64_t number;
    tt_socket *to;
    char *held;
    int at, len;
    bool late;
    struct tt_socket_end *next;
} tt_socket_end;

typedef struct {
    struct sockaddr_storage at;
    socklen_t size;
} tt_socket_place;

static tt_socket_end *tt_socket_ends;
static int64_t tt_socket_count;

static tt_socket_end **tt_socket_at(int64_t id) {
    tt_socket_end **at = &tt_socket_ends;
    while (*at != NULL && (*at)->number != id) at = &(*at)->next;
    return at;
}

static tt_socket_end *tt_socket_end_of(int64_t id, int line) {
    tt_socket_end *end = *tt_socket_at(id);
    if (end == NULL) tt_raise_os(EBADF, NULL, line);
    return end;
}

static tt_socket *tt_socket_of(int64_t id, int line) {
    tt_socket_end *held = tt_socket_end_of(id, line);
    return held == NULL ? NULL : held->to;
}

static int64_t tt_socket_named(tt_socket *s) {
    tt_socket_end *end = tt_alloc(sizeof(tt_socket_end));
    *end = (tt_socket_end){.number = ++tt_socket_count, .to = s, .next = tt_socket_ends};
    tt_socket_ends = end;
    s->uses++;
    return end->number;
}

static void tt_socket_freed(tt_socket *s) {
    if (s->uses > 0 || s->busy > 0 || s->fd >= 0) return;
    tt_free(s);
}

static void tt_socket_close(int64_t id, int line) {
    (void)line;
    tt_socket_end **at = tt_socket_at(id), *end = *at;
    if (end == NULL) return;
    tt_socket *s = end->to;
    *at = end->next;
    tt_free(end->held);
    tt_free(end);
    if (--s->uses > 0) return;
    tt_hc_tls_close(s->ssl);
    tt_hc_tls_context_free(s->ctx);
    int fd = s->fd;
    s->ssl = s->ctx = NULL;
    s->fd = -1;
    tt_socket_freed(s);
    TT_WAITED(close(fd));
}

static tt_socket *tt_socket_pin(int64_t id, int line) {
    tt_socket *s = tt_socket_of(id, line);
    if (s != NULL) s->busy++;
    return s;
}

static void tt_socket_left(tt_socket *s) {
    if (s == NULL) return;
    s->busy--;
    tt_socket_freed(s);
}

static int64_t tt_socket_share(int64_t id, int line) {
    tt_socket *s = tt_socket_of(id, line);
    return s == NULL ? 0 : tt_socket_named(s);
}

static tt_socket *tt_socket_over(int fd, int family, int kind, int proto, double limit) {
    tt_socket *s = tt_alloc(sizeof(tt_socket));
    *s = (tt_socket){.fd = fd, .family = family, .kind = kind, .proto = proto, .limit = limit};
    tt_sock_nonblock(fd);
    return s;
}

static int64_t tt_socket_open(int family, int kind, int proto, int line) {
    int fd = socket(family, kind, proto);
    if (fd >= 0) return tt_socket_named(tt_socket_over(fd, family, kind, proto, tt_sock_patience));
    tt_raise_os(errno, NULL, line);
    return 0;
}

static double tt_socket_clock(void) {
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return (double)now.tv_sec + 1e-9 * (double)now.tv_nsec;
}

static double tt_socket_until(tt_socket *s, int flags) {
    if (s->limit >= 0) return tt_socket_clock() + s->limit;
    return flags & MSG_DONTWAIT ? TT_SOCKET_AT_ONCE : -1;
}

static int tt_socket_wait(int fd, short events, double until, int line) {
    for (;;) {
        double left = until < 0 ? -1 : until - tt_socket_clock();
        int most = until < 0 || left > 2e6 ? -1 : left <= 0 ? 0 : tt_near_int(left * 1000) + 1;
        struct pollfd ready = {fd, events, 0};
        int came = TT_WAITED(poll(&ready, 1, most));
        if (came > 0) return 1;
        if (came == 0) return TT_SOCKET_LATE;
        if (errno != EINTR) tt_raise_os(errno, NULL, line);
        else if (!tt_interrupted(line)) continue;
        return TT_SOCKET_STOPPED;
    }
}

static int tt_socket_again(tt_socket *s, int given, short events, double until, const char *late, int line) {
    int why = errno;
    if (s->ssl != NULL) {
        int code = tt_hc_tls.ssl_error(s->ssl, given);
        bool reads = code == TT_HC_SSL_WANT_READ, writes = code == TT_HC_SSL_WANT_WRITE;
        if (!reads && !writes && (code != TT_HC_SSL_SYSCALL || why == 0)) return 0;
        if (reads || writes) why = EAGAIN;
        if (reads || writes) events = reads ? POLLIN : POLLOUT;
    }
    if (why == EINTR) return tt_interrupted(line) ? -1 : 1;
    if (why != EAGAIN || s->limit == 0 || until == TT_SOCKET_AT_ONCE) {
        tt_raise_os(why, NULL, line);
        return -1;
    }
    int came = tt_socket_wait(s->fd, events, until, line);
    if (came == TT_SOCKET_LATE) tt_raise(TT_TIMEOUT_ERROR, s->ssl == NULL ? "timed out" : late, line);
    return came;
}

static void tt_socket_clear(tt_socket *s) {
    errno = 0;
    if (s->ssl != NULL) tt_hc_tls.err_clear();
}

#ifndef TT_SSL_ERROR
#define TT_SSL_ERROR TT_O_S_ERROR
#endif

static int tt_socket_ended(tt_socket *s, int line) {
    char why[300] = "";
    if (s->ssl != NULL) tt_hc_tls_failed(why, sizeof why);
    if (why[0] == 0) return 0;
    tt_raise(TT_SSL_ERROR, why, line);
    return -1;
}

static int tt_socket_get(tt_socket *s, char *into, int room, int flags, int line) {
    double end = tt_socket_until(s, flags);
    for (;;) {
        socklen_t size = sizeof s->seen;
        tt_socket_clear(s);
        int got = s->ssl != NULL
                      ? tt_hc_tls.ssl_read(s->ssl, into, room)
                      : (int)recvfrom(s->fd, into, (size_t)room, flags, (struct sockaddr *)&s->seen, &size);
        if (got > 0 || (got == 0 && s->ssl == NULL)) return got;
        int again = tt_socket_again(s, got, POLLIN, end, "The read operation timed out", line);
        if (again <= 0) return again < 0 ? again : tt_socket_ended(s, line);
    }
}

static int tt_socket_gather(tt_socket *s, char *into, int room, int flags, int line) {
    bool parted = flags & (MSG_DONTWAIT | MSG_PEEK) || s->limit >= 0 || s->kind != SOCK_STREAM;
    int got = 0, more = 0;
    do {
        more = tt_socket_get(s, into + got, room - got, flags, line);
        if (more > 0) got += more;
    } while (flags & MSG_WAITALL && !parted && more > 0 && got < room);
    return more < 0 ? more : got;
}

static int tt_socket_put(tt_socket *s, const char *from, int64_t left, int flags, tt_socket_place *to, double until,
                         int line) {
    int n = left > TT_SOCKET_ROOM * 128 ? TT_SOCKET_ROOM * 128 : (int)left;
    if (s->ssl != NULL && n == 0) return 0;
    for (;;) {
        tt_socket_clear(s);
        int took = s->ssl != NULL ? tt_hc_tls.ssl_write(s->ssl, from, n)
                   : to != NULL   ? (int)sendto(s->fd, from, (size_t)n, flags, (struct sockaddr *)&to->at, to->size)
                                  : (int)send(s->fd, from, (size_t)n, flags);
        if (took > 0 || (took == 0 && s->ssl == NULL)) return took;
        int again = tt_socket_again(s, took, POLLOUT, until, "The write operation timed out", line);
        if (again == 0 && tt_socket_ended(s, line) == 0) tt_raise_os(EPIPE, NULL, line);
        if (again <= 0) return -1;
    }
}

static int tt_socket_path(tt_socket_place *p, tt_str *path, int line) {
    struct sockaddr_un *to = (struct sockaddr_un *)&p->at;
    bool named = path->len > 0 && path->ptr[0] != 0;
    if (path->len > (int64_t)sizeof to->sun_path - named) {
        tt_raise(TT_O_S_ERROR, "AF_UNIX path too long", line);
        return -1;
    }
    memcpy(to->sun_path, path->ptr, (size_t)path->len);
    p->size = (socklen_t)(offsetof(struct sockaddr_un, sun_path) + (size_t)path->len + named);
    return 1;
}

static int tt_socket_placed(tt_socket_place *p, tt_socket *s, tt_str *host, uint16_t port, uint32_t flow, uint32_t scope,
                            int line) {
    if (s == NULL) return -1;
    int family = s->family;
    p->at.ss_family = (sa_family_t)family;
    if (family == AF_UNIX) return tt_socket_path(p, host, line);
    char *name = tt_host_cstr(host, line);
    if (name == NULL) return -1;
    const char *sought = *name == 0 ? NULL : tt_sock_meant(name);
    struct addrinfo asked = {.ai_family = family, .ai_socktype = SOCK_DGRAM, .ai_flags = AI_PASSIVE}, *found = NULL;
    tt_sock_unresolved = TT_WAITED(getaddrinfo(sought, sought == NULL ? "0" : NULL, &asked, &found));
    tt_free(name);
    if (tt_sock_unresolved) return 0;
    memcpy(&p->at, found->ai_addr, found->ai_addrlen);
    p->size = found->ai_addrlen;
    freeaddrinfo(found);
    if (family == AF_INET6) {
        struct sockaddr_in6 *six = (struct sockaddr_in6 *)&p->at;
        six->sin6_port = htons(port);
        six->sin6_flowinfo = htonl(flow);
        if (scope != 0) six->sin6_scope_id = scope;
    } else {
        ((struct sockaddr_in *)&p->at)->sin_port = htons(port);
    }
    return 1;
}

static int tt_socket_reach(tt_socket *s, struct sockaddr *to, socklen_t size, int line) {
    if (connect(s->fd, to, size) == 0) return 0;
    int failed = errno;
    if (s->limit == 0 || (failed != EINPROGRESS && failed != EINTR)) return failed;
    int came = tt_socket_wait(s->fd, POLLOUT, tt_socket_until(s, 0), line);
    if (came <= 0) return came;
    socklen_t room = sizeof failed;
    if (getsockopt(s->fd, SOL_SOCKET, SO_ERROR, &failed, &room) != 0) return errno;
    return failed;
}

static int64_t tt_socket_connect(int64_t id, tt_str *host, uint16_t port, uint32_t flow, uint32_t scope, int line) {
    tt_socket_place to = {0};
    tt_socket *s = tt_socket_pin(id, line);
    int known = tt_socket_placed(&to, s, host, port, flow, scope, line);
    int came = known < 0 ? TT_SOCKET_STOPPED : TT_SOCKET_UNKNOWN;
    if (known > 0) came = tt_socket_reach(s, (struct sockaddr *)&to.at, to.size, line);
    tt_socket_left(s);
    return came;
}

static void tt_socket_fail(int code, int line) {
    if (code == TT_SOCKET_LATE) tt_raise(TT_TIMEOUT_ERROR, "timed out", line);
    else if (code > 0) tt_raise_os(code, NULL, line);
}

static int64_t tt_socket_dial(tt_str *host, int64_t port, double seconds, int line) {
    struct addrinfo asked = {.ai_family = AF_UNSPEC, .ai_socktype = SOCK_STREAM}, *found = NULL;
    char service[24], *name = tt_text_cstr(host, line);
    if (name == NULL) return -1;
    snprintf(service, sizeof service, "%lld", (long long)port);
    tt_sock_unresolved = TT_WAITED(getaddrinfo(name, service, &asked, &found));
    tt_free(name);
    if (tt_sock_unresolved) return 0;
    int64_t made = 0;
    int failed = 0;
    for (struct addrinfo *to = found; to != NULL && made == 0 && failed != TT_SOCKET_STOPPED; to = to->ai_next) {
        int family = to->ai_family, fd = socket(family, to->ai_socktype, to->ai_protocol);
        failed = errno;
        if (fd < 0) continue;
        tt_socket *s = tt_socket_over(fd, family, to->ai_socktype, to->ai_protocol, seconds);
        made = tt_socket_named(s);
        failed = tt_socket_reach(s, to->ai_addr, to->ai_addrlen, line);
        if (failed == 0) break;
        tt_socket_close(made, line);
        made = 0;
    }
    freeaddrinfo(found);
    if (made == 0) tt_socket_fail(failed, line);
    return made;
}

static int64_t tt_socket_bind(int64_t id, tt_str *host, uint16_t port, uint32_t flow, uint32_t scope, int line) {
    tt_socket_place to = {0};
    tt_socket *s = tt_socket_pin(id, line);
    int placed = tt_socket_placed(&to, s, host, port, flow, scope, line);
    if (placed > 0 && bind(s->fd, (struct sockaddr *)&to.at, to.size) != 0) tt_raise_os(errno, NULL, line);
    tt_socket_left(s);
    return placed;
}

static void tt_socket_listen(int64_t id, int backlog, int line) {
    tt_socket *s = tt_socket_of(id, line);
    if (s != NULL && listen(s->fd, backlog) != 0) tt_raise_os(errno, NULL, line);
}

static int64_t tt_socket_accept(int64_t id, int line) {
    tt_socket *s = tt_socket_pin(id, line);
    double until = s == NULL ? 0 : tt_socket_until(s, 0);
    int64_t taken = 0;
    while (s != NULL) {
        struct sockaddr_storage from = {0};
        socklen_t size = sizeof from;
        int fd = accept(s->fd, (struct sockaddr *)&from, &size);
        if (fd >= 0) {
            tt_socket *made = tt_socket_over(fd, s->family, s->kind, s->proto, tt_sock_patience);
            made->seen = from;
            taken = tt_socket_named(made);
            break;
        }
        if (tt_socket_again(s, -1, POLLIN, until, "timed out", line) <= 0) break;
    }
    tt_socket_left(s);
    return taken;
}

static void tt_socket_where(int64_t id, bool peer, int line) {
    tt_socket *s = tt_socket_of(id, line);
    if (s == NULL) return;
    socklen_t size = sizeof s->seen;
    struct sockaddr *into = (struct sockaddr *)&s->seen;
    int failed = peer ? getpeername(s->fd, into, &size) : getsockname(s->fd, into, &size);
    if (failed) tt_raise_os(errno, NULL, line);
}

static tt_str tt_socket_host(int64_t id, int line) {
    char shown[INET6_ADDRSTRLEN];
    tt_socket *s = tt_socket_of(id, line);
    if (s == NULL) return tt_no_str();
    tt_sock_address(&s->seen, shown, sizeof shown);
    return tt_outside_cstr(shown, line);
}

static int64_t tt_socket_port(int64_t id, int line) {
    char shown[INET6_ADDRSTRLEN];
    tt_socket *s = tt_socket_of(id, line);
    return s == NULL ? 0 : tt_sock_address(&s->seen, shown, sizeof shown);
}

static tt_bytes tt_socket_recv(int64_t id, int64_t most, int flags, int line) {
    tt_socket *s = tt_socket_of(id, line);
    if (s == NULL) return tt_no_str();
    if (s->ssl != NULL && flags != 0) {
        const char *why = "non-zero flags not allowed in calls to recv() on <class 'ssl.SSLSocket'>";
        tt_raise(TT_VALUE_ERROR, why, line);
        return tt_no_str();
    }
    int64_t size = most > INT_MAX ? INT_MAX : most;
    if (size == 0) return tt_no_str();
    tt_bytes into = tt_str_try(size, size, line);
    s->busy++;
    int got = into.len ? tt_socket_gather(s, into.ptr, (int)size, flags, line) : 0;
    tt_socket_left(s);
    tt_bytes given = got > 0 ? tt_bytes_new(into.ptr, got) : tt_no_str();
    tt_drop_bytes(&into);
    return given;
}

static tt_socket_end *tt_socket_fill(int64_t id, int line) {
    char part[TT_SOCKET_ROOM];
    tt_socket_end *end = tt_socket_end_of(id, line);
    if (end == NULL || end->at < end->len) return end;
    if (tt_sock_spoiled(end->late, line)) return NULL;
    tt_socket *s = tt_socket_pin(id, line);
    int got = tt_socket_get(s, part, TT_SOCKET_ROOM, 0, line);
    tt_socket_left(s);
    end = got > 0 ? tt_socket_end_of(id, line) : *tt_socket_at(id);
    if (end != NULL && got == TT_SOCKET_LATE) end->late = true;
    if (end == NULL || got <= 0) return NULL;
    if (end->at == end->len) end->at = end->len = 0;
    end->held = tt_realloc(end->held, (size_t)tt_size(end->len, got, 1));
    memcpy(end->held + end->len, part, (size_t)got);
    end->len += got;
    return end;
}

static void tt_socket_skip(int64_t id, int flags, int line) {
    char none = 0;
    tt_socket *s = tt_socket_pin(id, line);
    bool waits = s != NULL && s->limit != 0 && !(flags & MSG_DONTWAIT);
    int came = waits ? tt_socket_wait(s->fd, POLLIN, tt_socket_until(s, flags), line) : 1;
    if (came == TT_SOCKET_LATE) tt_raise(TT_TIMEOUT_ERROR, "timed out", line);
    if (s != NULL && came > 0) tt_socket_get(s, &none, 0, flags, line);
    tt_socket_left(s);
}

static tt_bytes tt_socket_take(int64_t id, int64_t most, bool whole_line, int line) {
    tt_text said = {0};
    char *stop = NULL;
    while (stop == NULL && (most < 0 || (int64_t)said.len < most)) {
        tt_socket_end *end = tt_socket_fill(id, line);
        if (end == NULL) break;
        char *from = end->held + end->at;
        int64_t n = end->len - end->at, room = most - (int64_t)said.len;
        if (most >= 0 && room < n) n = room;
        stop = whole_line ? memchr(from, '\n', (size_t)n) : NULL;
        if (stop != NULL) n = stop - from + 1;
        tt_text_put(&said, from, (size_t)n);
        end->at += (int)n;
    }
    tt_bytes got = tt_unwinding || said.len == 0 ? tt_no_str() : tt_bytes_new(said.ptr, (int64_t)said.len);
    tt_free(said.ptr);
    return got;
}

static int64_t tt_socket_send(int64_t id, tt_bytes *data, int flags, bool whole, int line) {
    tt_socket *s = tt_socket_pin(id, line);
    if (s == NULL) return 0;
    double until = tt_socket_until(s, flags);
    bool parted = s->limit >= 0 || s->kind != SOCK_STREAM || s->ssl != NULL || flags & MSG_DONTWAIT;
    int64_t sent = 0;
    int took = 0;
    do {
        took = tt_socket_put(s, data->ptr + sent, data->len - sent, flags, NULL, until, line);
        if (took > 0) sent += took;
    } while ((whole || !parted) && took >= 0 && sent < data->len);
    tt_socket_left(s);
    return sent;
}

static int64_t tt_socket_post(int64_t id, tt_bytes *data, int flags, tt_str *host, uint16_t port, int line) {
    tt_socket_place to = {0};
    tt_socket *s = tt_socket_pin(id, line);
    int64_t sent = TT_SOCKET_UNKNOWN;
    if (tt_socket_placed(&to, s, host, port, 0, 0, line) > 0)
        sent = tt_socket_put(s, data->ptr, data->len, flags, &to, tt_socket_until(s, flags), line);
    tt_socket_left(s);
    return sent;
}

static void tt_socket_limit(int64_t id, double seconds, int line) {
    tt_socket *s = tt_socket_of(id, line);
    if (s != NULL) s->limit = seconds;
}

static double tt_socket_patience(int64_t id, int line) {
    tt_socket *s = tt_socket_of(id, line);
    return s == NULL ? -1 : s->limit;
}

static void tt_socket_option(int64_t id, int level, int name, int value, int line) {
    tt_socket *s = tt_socket_of(id, line);
    if (s == NULL || setsockopt(s->fd, level, name, &value, sizeof value) == 0) return;
    tt_raise_os(errno, NULL, line);
}

static int64_t tt_socket_option_of(int64_t id, int level, int name, int line) {
    int held = 0;
    socklen_t size = sizeof held;
    tt_socket *s = tt_socket_of(id, line);
    if (s != NULL && getsockopt(s->fd, level, name, &held, &size) != 0) tt_raise_os(errno, NULL, line);
    return held;
}

static void tt_socket_shut(int64_t id, int how, int line) {
    tt_socket *s = tt_socket_of(id, line);
    if (s != NULL && shutdown(s->fd, how) != 0) tt_raise_os(errno, NULL, line);
}

static int64_t tt_socket_trait(int64_t id, int64_t which, int line) {
    tt_socket *s = tt_socket_of(id, line);
    if (s == NULL) return 0;
    return which == 0 ? s->family : which == 1 ? s->kind : s->proto;
}

static int64_t tt_socket_fd(int64_t id, int line) {
    (void)line;
    tt_socket_end *end = *tt_socket_at(id);
    return end == NULL ? -1 : end->to->fd;
}

static int tt_socket_greet(tt_socket *s, char *why, size_t room, int line) {
    double until = tt_socket_until(s, 0);
    const char *late = "_ssl.c:1006: The handshake operation timed out";
    for (;;) {
        tt_socket_clear(s);
        if (s->ssl == NULL) errno = EBADF;
        int done = s->ssl == NULL ? -1 : tt_hc_tls.ssl_connect(s->ssl);
        if (done == 1) return 1;
        int again = tt_socket_again(s, done, POLLIN, until, late, line);
        if (again > 0) continue;
        if (again == 0 && s->ssl != NULL) tt_hc_tls_describe(s->ssl, why, room);
        if (s->ssl) tt_hc_tls.ssl_free(s->ssl);
        s->ssl = NULL;
        return again;
    }
}

static tt_str tt_socket_secure(int64_t id, tt_str *host, bool chain, bool named, int line) {
    char why[300] = "";
    tt_socket *s = tt_socket_of(id, line);
    char *name = s == NULL ? NULL : tt_unbroken_cstr(host, TT_TYPE_ERROR, TT_BROKEN_ARGUMENT, line);
    if (name == NULL) return tt_no_str();
    tt_socket_end *end = *tt_socket_at(id);
    end->at = end->len = 0;
    end->late = false;
    if (s->ssl != NULL) tt_hc_tls.ssl_free(s->ssl);
    s->ssl = NULL;
    tt_hc_tls_context_free(s->ctx);
    s->ctx = tt_hc_tls_context(chain, NULL, why, sizeof why);
    if (s->ctx != NULL) s->ssl = tt_hc_tls_session(s->ctx, s->fd, name, named);
    tt_free(name);
    if (s->ctx != NULL && s->ssl == NULL) snprintf(why, sizeof why, "[SSL] the session was not made");
    s->busy++;
    int done = s->ssl == NULL ? 0 : tt_socket_greet(s, why, sizeof why, line);
    tt_socket_left(s);
    return done != 0 ? tt_no_str() : tt_outside_said(why);
}

static void tt_socket_found(tt_text *all, struct addrinfo *to) {
    char shown[INET6_ADDRSTRLEN], row[160];
    int port = tt_sock_address(to->ai_addr, shown, sizeof shown);
    bool wide = to->ai_family == AF_INET6;
    struct sockaddr_in6 *six = (void *)to->ai_addr;
    unsigned flow = wide ? ntohl(six->sin6_flowinfo) : 0, scope = wide ? six->sin6_scope_id : 0;
    int n = snprintf(row, sizeof row, "%d\t%d\t%d\t%u\t%u\t", to->ai_socktype, to->ai_protocol, port, flow, scope);
    tt_text_put(all, row, (size_t)n);
    tt_text_put(all, shown, strlen(shown));
    tt_text_put(all, "\t", 1);
    if (to->ai_canonname != NULL) tt_text_put(all, to->ai_canonname, strlen(to->ai_canonname));
    tt_text_put(all, "\n", 1);
}

static tt_str tt_socket_lookup(tt_str *host, bool given, tt_str *service, int family, int kind,
                               int proto, int flags, int line) {
    struct addrinfo asked = {.ai_family = family, .ai_socktype = kind}, *found = NULL;
    asked.ai_protocol = proto;
    asked.ai_flags = flags;
    char *name = tt_text_cstr(host, line), *port = name == NULL ? NULL : tt_text_cstr(service, line);
    if (port != NULL) tt_sock_unresolved = TT_WAITED(getaddrinfo(given ? name : NULL, *port ? port : NULL, &asked, &found));
    tt_free(name);
    tt_free(port);
    if (port == NULL || tt_sock_unresolved) return tt_no_str();
    tt_text all = {0};
    for (struct addrinfo *to = found; to != NULL; to = to->ai_next) tt_socket_found(&all, to);
    freeaddrinfo(found);
    return tt_outside_text(&all, line);
}
