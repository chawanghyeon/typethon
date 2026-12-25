#define TT_HTTPD_ROOM 65536

typedef struct tt_httpd {
    int64_t number;
    int fd, port;
    char host[INET6_ADDRSTRLEN];
    char *held;
    int64_t at, len;
    struct tt_httpd *next;
} tt_httpd;

static tt_httpd *tt_httpd_calls;
static int64_t tt_httpd_count;

static tt_httpd *tt_httpd_of(int64_t id, int line) {
    tt_httpd *c = tt_httpd_calls;
    while (c != NULL && c->number != id) c = c->next;
    if (c == NULL) tt_raise(TT_VALUE_ERROR, "I/O operation on closed file.", line);
    return c;
}

static int64_t tt_httpd_failed(int fd, int code, int line) {
    if (fd >= 0) close(fd);
    tt_raise_os(code, NULL, line);
    return -1;
}

static int64_t tt_httpd_listen(tt_str *host, int64_t port, int64_t backlog, int line) {
    struct addrinfo wanted = {.ai_family = AF_INET, .ai_socktype = SOCK_STREAM, .ai_flags = AI_PASSIVE}, *found = NULL;
    if (tt_sock_port_refused(port, line)) return -1;
    char service[8], *name = tt_cstr(host);
    snprintf(service, sizeof service, "%d", (int)port);
    int code = getaddrinfo(host->len ? name : NULL, service, &wanted, &found);
    tt_free(name);
    if (code != 0) {
        char said[200];
        snprintf(said, sizeof said, "[Errno %d] %s", code, gai_strerror(code));
        tt_raise(TT_O_S_ERROR, said, line);
        return -1;
    }
    int fd = socket(AF_INET, SOCK_STREAM, 0), failed = fd < 0 ? errno : 0;
    if (!failed) {
        fcntl(fd, F_SETFD, FD_CLOEXEC);
        tt_sock_allow(fd, SOL_SOCKET, SO_REUSEADDR);
        if (bind(fd, found->ai_addr, found->ai_addrlen) != 0 || listen(fd, (int)backlog) != 0) failed = errno;
    }
    freeaddrinfo(found);
    if (failed) return tt_httpd_failed(fd, failed, line);
    signal(SIGPIPE, SIG_IGN);
    return fd;
}

static int tt_httpd_bound(int64_t fd, char *host, size_t size, int line) {
    struct sockaddr_storage bound;
    socklen_t length = sizeof bound;
    if (getsockname((int)fd, (struct sockaddr *)&bound, &length) != 0) {
        tt_raise_os(errno, NULL, line);
        return 0;
    }
    return tt_sock_address(&bound, host, size);
}

static tt_str tt_httpd_host(int64_t fd, int line) {
    char host[INET6_ADDRSTRLEN] = "";
    tt_httpd_bound(fd, host, sizeof host, line);
    return tt_sock_name(host);
}

static int64_t tt_httpd_port(int64_t fd, int line) {
    char host[INET6_ADDRSTRLEN];
    return tt_httpd_bound(fd, host, sizeof host, line);
}

static int64_t tt_httpd_accept(int64_t fd, int line) {
    struct sockaddr_storage from;
    socklen_t length = sizeof from;
    int taken = -1;
    while (!tt_interrupted(line)) {
        struct pollfd heard = {(int)fd, POLLIN, 0};
        if (poll(&heard, 1, 500) <= 0) continue;
        taken = accept((int)fd, (struct sockaddr *)&from, &length);
        if (taken >= 0) break;
        if (errno != EINTR && errno != ECONNABORTED) return tt_httpd_failed(-1, errno, line);
    }
    if (taken < 0) return -1;
    fcntl(taken, F_SETFD, FD_CLOEXEC);
    tt_httpd *c = tt_alloc(sizeof(tt_httpd));
    *c = (tt_httpd){.number = ++tt_httpd_count, .fd = taken, .next = tt_httpd_calls};
    c->port = tt_sock_address(&from, c->host, sizeof c->host);
    c->held = tt_alloc(TT_HTTPD_ROOM);
    tt_httpd_calls = c;
    return c->number;
}

static tt_str tt_httpd_peer_host(int64_t id, int line) {
    tt_httpd *c = tt_httpd_of(id, line);
    return c == NULL ? tt_str_new("", 0) : tt_sock_name(c->host);
}

static int64_t tt_httpd_peer_port(int64_t id, int line) {
    tt_httpd *c = tt_httpd_of(id, line);
    return c == NULL ? 0 : c->port;
}

static void tt_httpd_patience(int64_t id, double seconds, int line) {
    tt_httpd *c = tt_httpd_of(id, line);
    if (c == NULL) return;
    struct timeval most = {(time_t)seconds, (suseconds_t)((seconds - (double)(time_t)seconds) * 1e6)};
    setsockopt(c->fd, SOL_SOCKET, SO_RCVTIMEO, &most, sizeof most);
    setsockopt(c->fd, SOL_SOCKET, SO_SNDTIMEO, &most, sizeof most);
}

static bool tt_httpd_stopped(int code, int line) {
    if (code == EINTR) return tt_interrupted(line);
    if (code == EAGAIN || code == EWOULDBLOCK) tt_raise(TT_TIMEOUT_ERROR, "timed out", line);
    else tt_raise_os(code, NULL, line);
    return true;
}

static bool tt_httpd_fill(tt_httpd *c, int line) {
    if (c->at < c->len) return true;
    for (;;) {
        ssize_t got = recv(c->fd, c->held, TT_HTTPD_ROOM, 0);
        if (got >= 0) {
            c->at = 0;
            c->len = got;
            return got > 0;
        }
        if (tt_httpd_stopped(errno, line)) return false;
    }
}

static tt_bytes tt_httpd_read(int64_t id, int64_t most, bool whole_line, int line) {
    tt_text t = {0};
    tt_httpd *c = tt_httpd_of(id, line);
    while (c != NULL && (most < 0 || (int64_t)t.len < most) && tt_httpd_fill(c, line)) {
        int64_t n = c->len - c->at, left = most - (int64_t)t.len;
        if (most >= 0 && left < n) n = left;
        char *from = c->held + c->at, *end = whole_line ? memchr(from, '\n', (size_t)n) : NULL;
        if (end != NULL) n = end - from + 1;
        tt_text_put(&t, from, (size_t)n);
        c->at += n;
        if (end != NULL) break;
    }
    tt_bytes read = tt_bytes_new(t.ptr != NULL ? t.ptr : "", (int64_t)t.len);
    tt_free(t.ptr);
    return read;
}

static void tt_httpd_write(int64_t id, tt_bytes *data, int line) {
    tt_httpd *c = tt_httpd_of(id, line);
    for (int64_t sent = 0; c != NULL && sent < data->len;) {
        ssize_t n = send(c->fd, data->ptr + sent, (size_t)(data->len - sent), 0);
        if (n >= 0) sent += n;
        else if (tt_httpd_stopped(errno, line)) return;
    }
}

static void tt_httpd_hang_up(int64_t id, int line) {
    (void)line;
    for (tt_httpd **at = &tt_httpd_calls; *at != NULL; at = &(*at)->next) {
        tt_httpd *c = *at;
        if (c->number != id) continue;
        *at = c->next;
        shutdown(c->fd, SHUT_WR);
        close(c->fd);
        tt_free(c->held);
        tt_free(c);
        return;
    }
}

static void tt_httpd_close(int64_t fd, int line) {
    (void)line;
    close((int)fd);
}
