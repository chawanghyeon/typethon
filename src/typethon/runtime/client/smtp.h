#define TT_SMTP_ROOM 8192

enum { TT_SMTP_LATE = -1, TT_SMTP_STOPPED = -2 };

typedef struct tt_smtp_link {
    int64_t number;
    int fd, at, len;
    void *ctx, *ssl;
    struct tt_smtp_link *next;
    char held[TT_SMTP_ROOM];
} tt_smtp_link;

static tt_smtp_link *tt_smtp_links;
static int64_t tt_smtp_opened;

static tt_smtp_link *tt_smtp_of(int64_t id, int line) {
    tt_smtp_link *k = tt_smtp_links;
    while (k != NULL && k->number != id) k = k->next;
    if (k == NULL) tt_raise_os(EBADF, NULL, line);
    return k;
}

static int tt_smtp_joined(int fd, double seconds, int line) {
    struct pollfd ready = {fd, POLLOUT, 0};
    int limit = seconds < 0 || seconds > 2e6 ? -1 : (int)(seconds * 1000) + 1, came = poll(&ready, 1, limit);
    while (came < 0 && errno == EINTR) {
        if (tt_interrupted(line)) return TT_SMTP_STOPPED;
        came = poll(&ready, 1, limit);
    }
    if (came == 0) return TT_SMTP_LATE;
    int failed = errno;
    socklen_t size = sizeof failed;
    if (came > 0) getsockopt(fd, SOL_SOCKET, SO_ERROR, &failed, &size);
    return failed;
}

static int tt_smtp_dial(struct addrinfo *to, double seconds, int *failed, int line) {
    int kind = to->ai_socktype, fd = socket(to->ai_family, kind, to->ai_protocol);
    *failed = fd < 0 ? errno : 0;
    if (fd < 0) return -1;
    tt_sock_nonblock(fd);
    if (connect(fd, to->ai_addr, to->ai_addrlen) != 0) *failed = errno;
    if (*failed == EINPROGRESS || *failed == EINTR) *failed = tt_smtp_joined(fd, seconds, line);
    if (*failed == 0) return fd;
    close(fd);
    return -1;
}

static void tt_smtp_settle(int fd, double seconds) {
    fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) & ~O_NONBLOCK);
    signal(SIGPIPE, SIG_IGN);
    if (seconds < 0) return;
    time_t whole = (time_t)seconds;
    struct timeval limit = {whole, (suseconds_t)((seconds - (double)whole) * 1e6)};
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &limit, sizeof limit);
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &limit, sizeof limit);
}

static int64_t tt_smtp_connect(tt_str *host, int64_t port, double seconds, int line) {
    struct addrinfo asked = {.ai_family = AF_UNSPEC, .ai_socktype = SOCK_STREAM}, *found = NULL;
    char service[24], *name = tt_path_cstr(host, line);
    if (name == NULL) return -1;
    snprintf(service, sizeof service, "%lld", (long long)port);
    tt_sock_unresolved = getaddrinfo(name, service, &asked, &found);
    tt_free(name);
    if (tt_sock_unresolved) return 0;
    int fd = -1, failed = 0;
    for (struct addrinfo *to = found; to != NULL && fd < 0 && failed != TT_SMTP_STOPPED; to = to->ai_next) {
        fd = tt_smtp_dial(to, seconds, &failed, line);
    }
    freeaddrinfo(found);
    if (fd < 0) {
        if (failed == TT_SMTP_LATE) tt_raise(TT_TIMEOUT_ERROR, "timed out", line);
        else if (failed != TT_SMTP_STOPPED) tt_raise_os(failed, NULL, line);
        return -1;
    }
    tt_smtp_settle(fd, seconds);
    tt_smtp_link *k = tt_alloc(sizeof(tt_smtp_link));
    k->number = ++tt_smtp_opened;
    k->fd = fd;
    k->at = k->len = 0;
    k->ctx = k->ssl = NULL;
    k->next = tt_smtp_links;
    tt_smtp_links = k;
    return k->number;
}

static int tt_smtp_again(tt_smtp_link *k, int given, const char *late, int line) {
    int why = errno;
    if (k->ssl != NULL) {
        int code = tt_hc_tls.ssl_error(k->ssl, given);
        bool waits = code == TT_HC_SSL_WANT_READ || code == TT_HC_SSL_WANT_WRITE;
        if (!waits && (code != TT_HC_SSL_SYSCALL || why == 0)) return 0;
        if (why == 0) return 1;
    }
    if (why == EINTR) return tt_interrupted(line) ? -1 : 1;
    if (why != EAGAIN && why != EWOULDBLOCK) tt_raise_os(why, NULL, line);
    else tt_raise(TT_TIMEOUT_ERROR, k->ssl == NULL ? "timed out" : late, line);
    return -1;
}

static void tt_smtp_clear(tt_smtp_link *k) {
    errno = 0;
    if (k->ssl != NULL) tt_hc_tls.err_clear();
}

static int tt_smtp_fill(tt_smtp_link *k, int line) {
    for (;;) {
        tt_smtp_clear(k);
        int got = k->ssl == NULL ? (int)recv(k->fd, k->held, sizeof k->held, 0)
                                 : tt_hc_tls.ssl_read(k->ssl, k->held, (int)sizeof k->held);
        k->at = 0;
        k->len = got > 0 ? got : 0;
        if (got > 0 || (got == 0 && k->ssl == NULL)) return got > 0;
        int again = tt_smtp_again(k, got, "The read operation timed out", line);
        if (again <= 0) return again;
    }
}

static tt_bytes tt_smtp_line(int64_t id, int64_t most, int line) {
    tt_text said = {0};
    tt_smtp_link *k = tt_smtp_of(id, line);
    int more = k == NULL ? -1 : 1;
    while (more > 0 && (int64_t)said.len < most) {
        if (k->at == k->len) more = tt_smtp_fill(k, line);
        if (more <= 0) break;
        char *from = k->held + k->at;
        size_t n = (size_t)(k->len - k->at), room = (size_t)most - said.len;
        if (room < n) n = room;
        char *end = memchr(from, '\n', n);
        if (end != NULL) n = (size_t)(end - from) + 1;
        tt_text_put(&said, from, n);
        k->at += (int)n;
        if (end != NULL) more = 0;
    }
    tt_bytes got = more < 0 || said.len == 0 ? tt_no_str() : tt_bytes_new(said.ptr, (int64_t)said.len);
    tt_free(said.ptr);
    return got;
}

static void tt_smtp_write(int64_t id, tt_bytes *data, int line) {
    tt_smtp_link *k = tt_smtp_of(id, line);
    for (int64_t sent = 0; k != NULL && sent < data->len;) {
        int64_t left = data->len - sent;
        int n = left > 65536 ? 65536 : (int)left;
        tt_smtp_clear(k);
        int took = k->ssl == NULL ? (int)send(k->fd, data->ptr + sent, (size_t)n, 0)
                                  : tt_hc_tls.ssl_write(k->ssl, data->ptr + sent, n);
        if (took > 0) {
            sent += took;
            continue;
        }
        int again = tt_smtp_again(k, took, "The write operation timed out", line);
        if (again == 0) tt_raise_os(EPIPE, NULL, line);
        if (again <= 0) return;
    }
}

static int tt_smtp_greet(tt_smtp_link *k, char *why, size_t room, int line) {
    for (;;) {
        tt_smtp_clear(k);
        int done = tt_hc_tls.ssl_connect(k->ssl);
        if (done == 1) return 1;
        int again = tt_smtp_again(k, done, "_ssl.c:1006: The handshake operation timed out", line);
        if (again > 0) continue;
        if (again == 0) tt_hc_tls_describe(k->ssl, why, room);
        tt_hc_tls.ssl_free(k->ssl);
        k->ssl = NULL;
        return again;
    }
}

static tt_str tt_smtp_secure(int64_t id, tt_str *host, bool chain, bool named, int line) {
    char why[300] = "";
    tt_smtp_link *k = tt_smtp_of(id, line);
    char *name = k == NULL ? NULL : tt_path_cstr(host, line);
    if (name == NULL) return tt_no_str();
    k->at = k->len = 0;
    if (k->ssl != NULL) tt_hc_tls.ssl_free(k->ssl);
    k->ssl = NULL;
    tt_hc_tls_context_free(k->ctx);
    k->ctx = tt_hc_tls_context(chain, why, sizeof why);
    if (k->ctx != NULL) k->ssl = tt_hc_tls_session(k->ctx, k->fd, name, named);
    tt_free(name);
    if (k->ctx != NULL && k->ssl == NULL) snprintf(why, sizeof why, "[SSL] the session was not made");
    int done = k->ssl == NULL ? 0 : tt_smtp_greet(k, why, sizeof why, line);
    return done != 0 ? tt_no_str() : tt_cstr_str(why);
}

static void tt_smtp_close(int64_t id, int line) {
    (void)line;
    tt_smtp_link **at = &tt_smtp_links;
    while (*at != NULL && (*at)->number != id) at = &(*at)->next;
    tt_smtp_link *k = *at;
    if (k == NULL) return;
    *at = k->next;
    tt_hc_tls_close(k->ssl);
    tt_hc_tls_context_free(k->ctx);
    close(k->fd);
    tt_free(k);
}

static void tt_smtp_say(tt_str *text, int line) {
    (void)line;
    fprintf(stderr, "%.*s", (int)text->len, text->ptr);
}
