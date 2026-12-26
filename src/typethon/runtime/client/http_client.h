enum { TT_NET_DONE, TT_NET_READ, TT_NET_WRITE, TT_NET_DNS, TT_NET_STEP };
enum { TT_NP_START, TT_NP_RESOLVE, TT_NP_CONNECT, TT_NP_TUNNEL, TT_NP_TLS, TT_NP_SEND, TT_NP_HEAD, TT_NP_BODY, TT_NP_DONE };
enum {
    TT_NE_NONE,
    TT_NE_CONNECT,
    TT_NE_CONNECT_TIMEOUT,
    TT_NE_READ_TIMEOUT,
    TT_NE_WRITE_TIMEOUT,
    TT_NE_READ,
    TT_NE_WRITE,
    TT_NE_PROTOCOL,
    TT_NE_REDIRECTS,
    TT_NE_UNSUPPORTED,
    TT_NE_URL,
    TT_NE_DECODING,
    TT_NE_CLOSED,
    TT_NE_TLS,
    TT_NE_PROXY,
    TT_NE_HEADER
};
enum { TT_NS_PLAIN, TT_NS_HTTPX, TT_NS_REQUESTS, TT_NS_URLLIB };

#define TT_NET_HEAD_MOST (100 * 1024)
#define TT_NET_LINKS_MOST 5
#define TT_NET_NOTES 6

#ifdef MSG_NOSIGNAL
#define TT_NET_NOSIGNAL MSG_NOSIGNAL
#else
#define TT_NET_NOSIGNAL 0
#endif

typedef struct {
    char *scheme, *host, *target, *userinfo;
    int port;
    bool secure;
} tt_net_url;

typedef struct tt_net_conn tt_net_conn;
struct tt_net_conn {
    int fd, port;
    void *ssl;
    char *host;
    bool secure;
    tt_net_conn *next;
};

typedef struct tt_net_client tt_net_client;
struct tt_net_client {
    tt_net_conn *idle;
    void *ctx;
    bool verify, closed, nameless;
    int refs, style;
    tt_net_cookie *cookies;
    tt_net_url proxies[2];
    tt_net_client *next;
    tt_str notes[TT_NET_NOTES];
    int64_t number;
    char *trusted;
};

typedef struct tt_net_req tt_net_req;
struct tt_net_req {
    tt_net_client *client;
    tt_net_url url;
    char *method, *headers, *login, *answer, *error_text;
    tt_net_buf body, out, in, raw, kept;
    tt_net_frame frame;
    tt_net_head head;
    double timeout, patience;
    int64_t max_redirects, redirects, out_sent, in_pos;
    bool async, resolved, reused, retried, keep, head_only, follow, foreign, plain;
    bool progressed;
    int phase, error, gai, sys, fd;
    struct addrinfo *addrs, *addr;
    tt_net_conn *conn;
    tt_net_cookie *jar;
    void *extra;
    tt_net_req *next;
};

static tt_net_client *tt_net_clients;
static tt_net_req *tt_net_reqs;

static int tt_net_fail(tt_net_req *r, int kind, const char *text) {
    if (r->error == TT_NE_NONE) {
        r->error = kind;
        r->error_text = tt_net_dup_text(text);
    }
    r->phase = TT_NP_DONE;
    return TT_NET_DONE;
}

static int tt_net_fail_errno(tt_net_req *r, int kind, int code) {
    char note[200];
    snprintf(note, sizeof note, "[Errno %d] %s", code, strerror(code));
    return tt_net_fail(r, kind, note);
}

static int tt_net_fail_gai(tt_net_req *r) {
    char text[200];
    snprintf(text, sizeof text, "[Errno %d] %s", r->gai, gai_strerror(r->gai));
    return tt_net_fail(r, TT_NE_CONNECT, text);
}

static void tt_net_url_clear(tt_net_url *u) {
    tt_free(u->scheme);
    tt_free(u->host);
    tt_free(u->target);
    tt_free(u->userinfo);
    memset(u, 0, sizeof *u);
}

static int tt_net_authority(tt_net_url *u, const char *a, int64_t n, char *why, size_t room) {
    const char *at = NULL;
    for (int64_t i = 0; i < n; i++) {
        if (a[i] == '@') at = a + i;
    }
    if (at != NULL) {
        u->userinfo = tt_net_dup(a, at - a);
        n -= at + 1 - a;
        a = at + 1;
    }
    const char *colon = NULL;
    const char *end = a + n;
    for (const char *p = a; p < end; p++) {
        if (*p == ']') colon = NULL;
        else if (*p == ':') colon = p;
    }
    int64_t hostlen = colon != NULL ? colon - a : n;
    if (hostlen > 1 && a[0] == '[' && a[hostlen - 1] == ']') u->host = tt_net_dup(a + 1, hostlen - 2);
    else u->host = tt_net_dup(a, hostlen);
    for (char *h = u->host; *h; h++) *h = (char)tt_tolower((unsigned char)*h);
    long port = u->secure ? 443 : 80;
    if (colon != NULL && colon + 1 < end) {
        const char *digit = colon + 1;
        port = 0;
        while (digit < end && tt_isdigit((unsigned char)*digit) && port <= 65535) port = port * 10 + (*digit++ - '0');
        if (digit != end || port > 65535) {
            snprintf(why, room, "Invalid port: '%.*s'", (int)(end - colon - 1), colon + 1);
            return TT_NE_URL;
        }
    }
    u->port = (int)port;
    if (u->host[0] == 0) {
        snprintf(why, room, "No host given in the URL");
        return TT_NE_URL;
    }
    return TT_NE_NONE;
}

static int64_t tt_net_control(const char *s, int64_t n) {
    for (int64_t i = 0; i < n; i++) {
        if ((unsigned char)s[i] < 0x20 || s[i] == 0x7f) return i;
    }
    return -1;
}

static int tt_net_unprintable(const char *s, int64_t at, char *why, size_t room) {
    char shown[16];
    long long place = 0;
    for (int64_t i = 0; i < at; i++) place += ((unsigned char)s[i] & 0xC0) != 0x80;
    const char *found = strchr("\tt\nn\rr", s[at]);
    if (s[at] != 0 && found != NULL) snprintf(shown, sizeof shown, "\\%c", found[1]);
    else snprintf(shown, sizeof shown, "\\x%02x", (unsigned)(unsigned char)s[at]);
    snprintf(why, room, "Invalid non-printable ASCII character in URL, '%s' at position %lld.", shown, place);
    return TT_NE_URL;
}

static int tt_net_url_parse(const char *s, int64_t n, tt_net_url *u, char *why, size_t room, int style) {
    memset(u, 0, sizeof *u);
    int64_t at = 0;
    int64_t control = tt_net_control(s, n);
    if (control >= 0 && style != TT_NS_REQUESTS) return tt_net_unprintable(s, control, why, room);
    while (at + 2 < n && s[at] != '/' && s[at] != '?' && !(s[at] == ':' && s[at + 1] == '/' && s[at + 2] == '/')) at++;
    if (at + 2 >= n || s[at] != ':') {
        snprintf(why, room, "Request URL is missing an 'http://' or 'https://' protocol.");
        return TT_NE_UNSUPPORTED;
    }
    u->scheme = tt_net_dup(s, at);
    for (char *c = u->scheme; *c; c++) *c = (char)tt_tolower((unsigned char)*c);
    u->secure = strcmp(u->scheme, "https") == 0;
    if (!u->secure && strcmp(u->scheme, "http") != 0) {
        snprintf(why, room, "Request URL has an unsupported protocol '%s://'.", u->scheme);
        return TT_NE_UNSUPPORTED;
    }
    int64_t start = at + 3, stop = start;
    while (stop < n && s[stop] != '/' && s[stop] != '?' && s[stop] != '#') stop++;
    if (control >= 0 && control < stop) return tt_net_unprintable(s, control, why, room);
    int kind = tt_net_authority(u, s + start, stop - start, why, room);
    int64_t end = stop;
    while (end < n && s[end] != '#') end++;
    tt_net_buf target = {NULL, 0, 0};
    if (stop == end || s[stop] == '?') tt_net_put(&target, "/", 1);
    tt_net_target(&target, s + stop, end - stop);
    u->target = tt_net_take_text(&target);
    return kind;
}

static void tt_net_hostport(const tt_net_url *u, tt_net_buf *out) {
    bool colons = strchr(u->host, ':') != NULL;
    char port[16];
    snprintf(port, sizeof port, ":%d", u->port);
    if (colons) tt_net_put(out, "[", 1);
    tt_net_put_text(out, u->host);
    if (colons) tt_net_put(out, "]", 1);
    if (u->port != (u->secure ? 443 : 80)) tt_net_put_text(out, port);
}

static void tt_net_origin(const tt_net_url *u, tt_net_buf *out) {
    tt_net_put_text(out, u->scheme);
    tt_net_put(out, "://", 3);
    tt_net_hostport(u, out);
}

static void tt_net_dots(tt_net_buf *path) {
    tt_net_buf out = {NULL, 0, 0};
    int64_t i = 0, tail = path->len;
    for (int64_t k = 0; k < path->len; k++) {
        if (path->ptr[k] == '?' || path->ptr[k] == '#') {
            tail = k;
            break;
        }
    }
    while (i < tail) {
        int64_t end = i + 1;
        while (end < tail && path->ptr[end] != '/') end++;
        int64_t size = end - i - 1;
        const char *seg = path->ptr + i + 1;
        bool dot = size == 1 && seg[0] == '.';
        bool up = size == 2 && seg[0] == '.' && seg[1] == '.';
        if (up) {
            while (out.len > 0 && out.ptr[out.len - 1] != '/') out.len--;
            if (out.len > 0) out.len--;
        }
        if (!dot && !up) tt_net_put(&out, path->ptr + i, end - i);
        if ((dot || up) && end == tail) tt_net_put(&out, "/", 1);
        i = end;
    }
    tt_net_put(&out, path->ptr + tail, path->len - tail);
    tt_net_clear(path);
    *path = out;
}

static char *tt_net_locate(const tt_net_url *base, const char *loc, int64_t n) {
    tt_net_buf out = {NULL, 0, 0};
    const char *colon = memchr(loc, ':', (size_t)n);
    const char *slash = memchr(loc, '/', (size_t)n);
    if (colon != NULL && colon + 2 < loc + n && colon[1] == '/' && (slash == NULL || slash > colon)) {
        tt_net_put(&out, loc, n);
        return tt_net_take_text(&out);
    }
    if (n >= 2 && loc[0] == '/' && loc[1] == '/') {
        tt_net_put_text(&out, base->scheme);
        tt_net_put(&out, ":", 1);
        tt_net_put(&out, loc, n);
        return tt_net_take_text(&out);
    }
    tt_net_origin(base, &out);
    if (n > 0 && loc[0] == '/') {
        tt_net_put(&out, loc, n);
    } else if (n > 0 && loc[0] == '?') {
        const char *query = strchr(base->target, '?');
        tt_net_put(&out, base->target, query ? query - base->target : (int64_t)strlen(base->target));
        tt_net_put(&out, loc, n);
    } else {
        int64_t size = (int64_t)strcspn(base->target, "?");
        while (loc[0] != '#' && size > 0 && base->target[size - 1] != '/') size--;
        tt_net_put(&out, base->target, loc[0] == '#' ? (int64_t)strlen(base->target) : size);
        tt_net_put(&out, loc, n);
    }
    int64_t from = (int64_t)strlen(base->scheme) + 3;
    tt_net_buf rest = {NULL, 0, 0};
    tt_net_put(&rest, out.ptr + from, out.len - from);
    int64_t path = 0;
    while (path < rest.len && rest.ptr[path] != '/') path++;
    tt_net_buf tail = {NULL, 0, 0};
    tt_net_put(&tail, rest.ptr + path, rest.len - path);
    tt_net_dots(&tail);
    out.len = from + path;
    tt_net_put(&out, tail.ptr, tail.len);
    tt_net_clear(&rest);
    tt_net_clear(&tail);
    return tt_net_take_text(&out);
}

static void tt_net_conn_close(tt_net_conn *c) {
    tt_hc_tls_close(c->ssl);
    close(c->fd);
    tt_free(c->host);
    tt_free(c);
}

static bool tt_net_conn_alive(tt_net_conn *c) {
    struct pollfd p = {c->fd, POLLIN, 0};
    return poll(&p, 1, 0) == 0;
}

static tt_net_conn *tt_net_conn_pop(tt_net_client *client, const tt_net_url *u) {
    tt_net_conn **link = &client->idle;
    while (*link != NULL) {
        tt_net_conn *c = *link;
        bool same = c->port == u->port && c->secure == u->secure && strcmp(c->host, u->host) == 0;
        if (!same && tt_net_conn_alive(c)) {
            link = &c->next;
            continue;
        }
        *link = c->next;
        if (same && tt_net_conn_alive(c)) return c;
        tt_net_conn_close(c);
    }
    return NULL;
}

static void tt_net_conn_park(tt_net_client *client, tt_net_conn *c) {
    int count = 0;
    tt_net_conn **link = &client->idle;
    while (*link != NULL && ++count < 16) link = &(*link)->next;
    while (*link != NULL) {
        tt_net_conn *old = *link;
        *link = old->next;
        tt_net_conn_close(old);
    }
    c->next = client->idle;
    client->idle = c;
}

static void tt_net_conn_done(tt_net_req *r) {
    tt_net_conn *c = r->conn;
    r->conn = NULL;
    if (c == NULL) return;
    if (r->keep && r->in.len == 0 && r->error == TT_NE_NONE && !r->client->closed) tt_net_conn_park(r->client, c);
    else tt_net_conn_close(c);
}

static ssize_t tt_net_raw(const tt_net_conn *c, bool write, char *buf, int n) {
    ssize_t k = write ? send(c->fd, buf, (size_t)n, TT_NET_NOSIGNAL) : recv(c->fd, buf, (size_t)n, 0);
    return k;
}

static int tt_net_io(tt_net_req *r, bool write, char *buf, int n) {
    tt_net_conn *c = r->conn;
    if (c->ssl == NULL) {
        ssize_t k = tt_net_raw(c, write, buf, n);
        while (k < 0 && errno == EINTR) k = tt_net_raw(c, write, buf, n);
        if (k >= 0) return (int)k;
        if (errno != EAGAIN && errno != EWOULDBLOCK) {
            r->sys = errno;
            return -2;
        }
        return write ? -3 : -1;
    }
    tt_hc_tls.err_clear();
    int k = write ? tt_hc_tls.ssl_write(c->ssl, buf, n) : tt_hc_tls.ssl_read(c->ssl, buf, n);
    if (k > 0) return k;
    int why = tt_hc_tls.ssl_error(c->ssl, k);
    if (why == TT_HC_SSL_WANT_READ) return -1;
    if (why == TT_HC_SSL_WANT_WRITE) return -3;
    if (why == TT_HC_SSL_ZERO_RETURN || (why == TT_HC_SSL_SYSCALL && k == 0)) return 0;
    char said[200] = "x";
    if (why == TT_HC_SSL_FAILED) tt_hc_tls_failed(said, sizeof said);
    if (!write && said[0] == 0) return 0;
    r->sys = why == TT_HC_SSL_SYSCALL ? errno : EIO;
    return -2;
}

#define TT_NW(k) ((k) == -1 ? TT_NET_READ : (k) == -3 ? TT_NET_WRITE : 0)

static tt_net_req *tt_net_of(int64_t handle) { return (tt_net_req *)(intptr_t)handle; }

static void tt_net_rewind(tt_net_req *r) { r->out.len = r->in.len = r->in_pos = r->out_sent = 0; }

static int tt_net_fill(tt_net_req *r) {
    tt_net_reserve(&r->in, 16384);
    return tt_net_io(r, false, r->in.ptr + r->in.len, 16384);
}

static int tt_net_retry(tt_net_req *r) {
    tt_net_conn *c = r->conn;
    r->conn = NULL;
    if (c != NULL) tt_net_conn_close(c);
    r->reused = false;
    r->retried = true;
    tt_net_rewind(r);
    r->phase = TT_NP_RESOLVE;
    return TT_NET_STEP;
}

static bool tt_net_repeatable(const tt_net_req *r) {
    static const char *const names[] = {"GET", "HEAD", "PUT", "DELETE", "OPTIONS", "TRACE", NULL};
    for (int i = 0; names[i] != NULL; i++) {
        if (strcmp(r->method, names[i]) == 0) return true;
    }
    return r->out_sent == 0;
}

static int tt_net_lost(tt_net_req *r, bool writing, int k) {
    bool fresh = r->in.len == 0 && r->head.status == 0;
    if (r->reused && !r->retried && fresh && tt_net_repeatable(r)) return tt_net_retry(r);
    if (k == -2) return tt_net_fail_errno(r, writing ? TT_NE_WRITE : TT_NE_READ, r->sys);
    return tt_net_fail(r, TT_NE_PROTOCOL, "Server disconnected without sending a response.");
}

static void tt_net_base64(tt_net_buf *out, const char *p, int64_t n) {
    static const char table[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    for (int64_t i = 0; i < n; i += 3) {
        uint32_t chunk = (uint32_t)(unsigned char)p[i] << 16;
        if (i + 1 < n) chunk |= (uint32_t)(unsigned char)p[i + 1] << 8;
        if (i + 2 < n) chunk |= (uint32_t)(unsigned char)p[i + 2];
        char four[4] = {table[chunk >> 18], table[(chunk >> 12) & 63], '=', '='};
        if (i + 1 < n) four[2] = table[(chunk >> 6) & 63];
        if (i + 2 < n) four[3] = table[chunk & 63];
        tt_net_put(out, four, 4);
    }
}

static int tt_net_hex_digit(char c) {
    if (!tt_isxdigit((unsigned char)c)) return -1;
    return tt_isdigit((unsigned char)c) ? c - '0' : (c | 32) - 'a' + 10;
}

static void tt_net_unquote(tt_net_buf *out, const char *p, int64_t n) {
    for (int64_t i = 0; i < n; i++) {
        int high = p[i] == '%' && i + 2 < n ? tt_net_hex_digit(p[i + 1]) : -1;
        int low = high >= 0 ? tt_net_hex_digit(p[i + 2]) : -1;
        char byte = (char)(low >= 0 ? high * 16 + low : p[i]);
        tt_net_put(out, &byte, 1);
        if (low >= 0) i += 2;
    }
}

static bool tt_net_line_is(const char *line, size_t size, const char *name) {
    size_t n = strlen(name);
    return size >= n && strncasecmp(line, name, n) == 0;
}

static bool tt_net_line_skipped(const tt_net_req *r, const char *line, size_t size) {
    if (tt_net_line_is(line, size, "content-length:")) return true;
    if (r->foreign && tt_net_line_is(line, size, "host:")) return true;
    if (r->redirects > 0 && tt_net_line_is(line, size, "cookie:")) return true;
    bool moved = r->redirects > 0 && r->client->style == TT_NS_REQUESTS;
    if (moved && tt_net_line_is(line, size, "proxy-authorization:")) return true;
    if ((r->foreign || r->login != NULL || r->answer != NULL) && tt_net_line_is(line, size, "authorization:")) return true;
    return r->plain && (tt_net_line_is(line, size, "content-type:") || tt_net_line_is(line, size, "transfer-encoding:"));
}

static void tt_net_headers_out(tt_net_req *r) {
    const char *line = r->headers;
    while (*line) {
        const char *end = strchr(line, '\n');
        size_t len = tt_net_line_size(line, end);
        if (len > 0 && !tt_net_line_skipped(r, line, len)) {
            tt_net_put_unpacked(&r->out, line, (int64_t)len);
            tt_net_put(&r->out, "\r\n", 2);
        }
        if (!end) break;
        line = end + 1;
    }
}

static tt_net_buf tt_net_coded(tt_net_buf *plain) {
    tt_net_buf coded = {NULL, 0, 0};
    tt_net_base64(&coded, plain->ptr, plain->len);
    tt_net_clear(plain);
    return coded;
}

static char *tt_net_userinfo(const tt_net_url *u, int style) {
    const char *info = u->userinfo;
    const char *colon = info != NULL ? strchr(info, ':') : NULL;
    if (info == NULL || info[0] == 0 || strcmp(info, ":") == 0) return NULL;
    if (colon == NULL && style != TT_NS_HTTPX) return NULL;
    tt_net_buf plain = {NULL, 0, 0};
    tt_net_unquote(&plain, info, colon != NULL ? colon - info : (int64_t)strlen(info));
    tt_net_put(&plain, ":", 1);
    if (colon != NULL) tt_net_unquote(&plain, colon + 1, (int64_t)strlen(colon + 1));
    tt_net_buf out = tt_net_coded(&plain);
    return tt_net_take_text(&out);
}

static const tt_net_url *tt_net_proxy_of(const tt_net_req *r) {
    const tt_net_url *proxy = &r->client->proxies[r->url.secure];
    return proxy->host != NULL ? proxy : NULL;
}

static void tt_net_proxy_login(tt_net_req *r, const tt_net_url *proxy) {
    char *login = tt_net_userinfo(proxy, r->client->style);
    if (login == NULL) return;
    tt_net_put_text(&r->out, "Proxy-Authorization: Basic ");
    tt_net_put_text(&r->out, login);
    tt_net_put(&r->out, "\r\n", 2);
    tt_free(login);
}

static bool tt_net_cookie_breaks(const char *said, int64_t i, int64_t n, bool strict) {
    char c = said[i], next = i + 1 < n ? said[i + 1] : 'x';
    if (strict) return (c & 0x80) || memchr("\0\r\n\v\f", c, 5) != NULL || ((i == 0 || i == n - 1) && (c == ' ' || c == '\t'));
    return (c == '\n' && next != ' ' && next != '\t') || (c == '\r' && next != ' ' && next != '\t' && next != '\n');
}

static void tt_net_cookies_check(tt_net_req *r, int64_t start) {
    const char *said = r->out.ptr + start + strlen("Cookie: ");
    int64_t n = r->out.len - start - (int64_t)strlen("Cookie: \r\n");
    bool refused = false;
    for (int64_t i = 0; i < n; i++) refused = refused || tt_net_cookie_breaks(said, i, n, r->client->style == TT_NS_HTTPX);
    if (!refused) return;
    char *line = tt_net_packed(said, n);
    tt_net_fail(r, TT_NE_HEADER, line);
    tt_free(line);
}

static void tt_net_cookies_out(tt_net_req *r) {
    const char *seen = NULL;
    int64_t size = 0;
    if (r->client->style == TT_NS_PLAIN) return;
    if (r->redirects == 0 && tt_net_find_header(r->headers, "cookie", &seen, &size)) return;
    if (r->kept.len > 0) {
        tt_net_put(&r->out, r->kept.ptr, r->kept.len);
        return;
    }
    bool first = r->redirects == 0 || r->client->style == TT_NS_REQUESTS;
    tt_net_cookie *all = tt_net_cookies_copy(first ? r->jar : r->client->cookies);
    tt_net_cookies_keep(&all, r->url.host, r->url.target, r->url.secure);
    int64_t start = r->out.len;
    tt_net_cookies_write(all, &r->out);
    tt_net_cookies_check(r, start);
    if (r->client->style == TT_NS_REQUESTS) tt_net_put(&r->kept, r->out.ptr + start, r->out.len - start);
}

static void tt_net_build(tt_net_req *r) {
    const char *seen = NULL;
    int64_t size = 0;
    tt_net_buf *o = &r->out;
    const tt_net_url *proxy = r->url.secure ? NULL : tt_net_proxy_of(r);
    tt_net_put_text(o, r->method);
    tt_net_put(o, " ", 1);
    if (proxy != NULL) tt_net_origin(&r->url, o);
    tt_net_put_text(o, r->url.target);
    tt_net_put_text(o, " HTTP/1.1\r\n");
    if (r->foreign || !tt_net_find_header(r->headers, "host", &seen, &size)) {
        tt_net_put_text(o, "Host: ");
        tt_net_hostport(&r->url, o);
        tt_net_put(o, "\r\n", 2);
    }
    if (proxy != NULL) tt_net_proxy_login(r, proxy);
    tt_net_headers_out(r);
    tt_net_cookies_out(r);
    if (r->login != NULL && !r->foreign) {
        tt_net_put_text(o, "Authorization: Basic ");
        tt_net_put_text(o, r->login);
        tt_net_put(o, "\r\n", 2);
    }
    if (r->answer != NULL) {
        tt_net_put_text(o, "Authorization: ");
        tt_net_put_text(o, r->answer);
        tt_net_put(o, "\r\n", 2);
    }
    bool sends = strcmp(r->method, "POST") == 0 || strcmp(r->method, "PUT") == 0 || strcmp(r->method, "PATCH") == 0;
    if (r->body.len > 0 || sends) {
        char length[64];
        snprintf(length, sizeof length, "Content-Length: %lld\r\n", (long long)r->body.len);
        tt_net_put_text(o, length);
    }
    tt_net_put(o, "\r\n", 2);
    tt_net_put(o, r->body.ptr, r->body.len);
    r->out_sent = 0;
    r->head_only = strcmp(r->method, "HEAD") == 0;
}

static const tt_net_url *tt_net_next_host(const tt_net_req *r) {
    const tt_net_url *proxy = tt_net_proxy_of(r);
    return proxy != NULL ? proxy : &r->url;
}

static void tt_net_lookup(tt_net_req *r) {
    struct addrinfo hints;
    memset(&hints, 0, sizeof hints);
    hints.ai_family = AF_UNSPEC;
    hints.ai_socktype = SOCK_STREAM;
    const tt_net_url *next = tt_net_next_host(r);
    char port[16], *host = tt_net_dup(next->host, (int64_t)strlen(next->host));
    snprintf(port, sizeof port, "%d", next->port);
    r->addrs = NULL;
    r->gai = TT_WAITED(getaddrinfo(host, port, &hints, &r->addrs));
    tt_free(host);
    if (r->gai != 0) r->addrs = NULL;
    r->resolved = true;
}

static bool tt_net_built(tt_net_req *r) {
    if (r->out.len == 0) tt_net_build(r);
    return r->error == TT_NE_NONE;
}

static int tt_net_do_start(tt_net_req *r) {
    if (r->client->style != TT_NS_HTTPX && !r->url.secure && !tt_net_built(r)) return TT_NET_DONE;
    r->conn = tt_net_conn_pop(r->client, &r->url);
    r->reused = r->conn != NULL;
    r->phase = r->reused ? TT_NP_SEND : TT_NP_RESOLVE;
    return TT_NET_STEP;
}

static int tt_net_do_resolve(tt_net_req *r) {
    if (!r->resolved) {
        if (r->async && !tt_hc_is_address(tt_net_next_host(r)->host)) return TT_NET_DNS;
        tt_net_lookup(r);
    }
    if (r->gai != 0) return tt_net_fail_gai(r);
    r->addr = r->addrs;
    r->phase = TT_NP_CONNECT;
    return TT_NET_STEP;
}

static int tt_net_open_socket(tt_net_req *r) {
    struct addrinfo *a = r->addr;
    int fd = socket(a->ai_family, a->ai_socktype, a->ai_protocol);
    if (fd < 0) return -1;
    int on = 1;
    fcntl(fd, F_SETFL, fcntl(fd, F_GETFL, 0) | O_NONBLOCK);
    fcntl(fd, F_SETFD, FD_CLOEXEC);
    setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &on, sizeof on);
#ifdef SO_NOSIGPIPE
    setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &on, sizeof on);
#endif
    return fd;
}

static int tt_net_connected(tt_net_req *r) {
    tt_net_conn *c = tt_alloc(sizeof(tt_net_conn));
    *c = (tt_net_conn){r->fd, r->url.port, NULL, tt_net_dup_text(r->url.host), r->url.secure, NULL};
    r->conn = c;
    r->fd = -1;
    freeaddrinfo(r->addrs);
    r->addrs = r->addr = NULL;
    r->resolved = false;
    r->phase = !r->url.secure ? TT_NP_SEND : tt_net_proxy_of(r) != NULL ? TT_NP_TUNNEL : TT_NP_TLS;
    r->progressed = true;
    return TT_NET_STEP;
}

static int tt_net_next_address(tt_net_req *r, int code) {
    r->sys = code;
    if (r->fd >= 0) close(r->fd);
    r->fd = -1;
    r->addr = r->addr->ai_next;
    return TT_NET_STEP;
}

static int tt_net_do_connect(tt_net_req *r) {
    if (r->fd >= 0) {
        struct pollfd probe = {r->fd, POLLOUT, 0};
        if (poll(&probe, 1, 0) == 0) return TT_NET_WRITE;
        int err = 0;
        socklen_t size = sizeof err;
        getsockopt(r->fd, SOL_SOCKET, SO_ERROR, &err, &size);
        if (err == 0) return tt_net_connected(r);
        tt_net_next_address(r, err);
    }
    while (r->addr != NULL) {
        r->fd = tt_net_open_socket(r);
        if (r->fd < 0) {
            r->addr = r->addr->ai_next;
            r->sys = errno;
            continue;
        }
        int rc = connect(r->fd, r->addr->ai_addr, r->addr->ai_addrlen);
        int code = errno;
        if (rc == 0) return tt_net_connected(r);
        if (code == EINPROGRESS) return TT_NET_WRITE;
        tt_net_next_address(r, code);
    }
    return tt_net_fail_errno(r, TT_NE_CONNECT, r->sys);
}

static int tt_net_do_tls(tt_net_req *r) {
    tt_net_conn *c = r->conn;
    tt_net_client *client = r->client;
    char text[300];
    if (c->ssl == NULL) {
        if (client->ctx == NULL) client->ctx = tt_hc_tls_context(client->verify, client->trusted, text, sizeof text);
        if (client->ctx == NULL) return tt_net_fail(r, client->trusted != NULL ? TT_NE_TLS : TT_NE_CONNECT, text);
        c->ssl = tt_hc_tls_session(client->ctx, c->fd, r->url.host, client->verify && !client->nameless);
        if (c->ssl == NULL) return tt_net_fail(r, TT_NE_CONNECT, "[SSL] the TLS session could not be created");
    }
    tt_hc_tls.err_clear();
    int rc = tt_hc_tls.ssl_connect(c->ssl);
    if (rc == 1) {
        r->phase = TT_NP_SEND;
        r->progressed = true;
        return TT_NET_STEP;
    }
    int code = tt_hc_tls.ssl_error(c->ssl, rc);
    if (code == TT_HC_SSL_WANT_READ) return TT_NET_READ;
    if (code == TT_HC_SSL_WANT_WRITE) return TT_NET_WRITE;
    tt_hc_tls_describe(c->ssl, text, sizeof text);
    return tt_net_fail(r, code == TT_HC_SSL_SYSCALL ? TT_NE_CONNECT : TT_NE_TLS, text);
}

static int tt_net_push(tt_net_req *r) {
    while (r->out_sent < r->out.len) {
        int64_t left = r->out.len - r->out_sent;
        int k = tt_net_io(r, true, r->out.ptr + r->out_sent, (int)(left < 65536 ? left : 65536));
        if (TT_NW(k)) return TT_NW(k);
        if (k <= 0) return tt_net_lost(r, true, k);
        r->out_sent += k;
        r->progressed = true;
    }
    return TT_NET_STEP;
}

static int tt_net_do_send(tt_net_req *r) {
    if (!tt_net_built(r)) return TT_NET_DONE;
    int step = tt_net_push(r);
    if (step == TT_NET_STEP) r->phase = TT_NP_HEAD;
    return step;
}

static int64_t tt_net_head_end(const tt_net_buf *in, int64_t from) {
    for (int64_t i = from; i + 3 < in->len; i++) {
        if (memcmp(in->ptr + i, "\r\n\r\n", 4) == 0) return i + 4;
    }
    return -1;
}

static void tt_net_head_clear(tt_net_head *h) {
    tt_free(h->reason);
    tt_net_clear(&h->headers);
    *h = (tt_net_head){0, 0, NULL, {NULL, 0, 0}};
}

static int64_t tt_net_length(tt_net_text digits) {
    int64_t size = 0;
    for (int64_t i = 0; i < digits.len; i++) {
        if (!tt_isdigit((unsigned char)digits.ptr[i])) return -1;
        if (size < (int64_t)1 << 56) size = size * 10 + (digits.ptr[i] - '0');
    }
    return digits.len > 0 ? size : -1;
}

static int64_t tt_net_lengths(const char *v, int64_t n) {
    int64_t first = -1;
    for (int64_t at = 0; at <= n;) {
        int64_t end = at;
        while (end < n && v[end] != ',') end++;
        int64_t size = tt_net_length(tt_net_trim(v + at, end - at));
        if (size < 0 || (at > 0 && size != first)) return -1;
        first = size;
        at = end + 1;
    }
    return first;
}

static int tt_net_framing(tt_net_req *r, const char *blob) {
    const char *v = NULL;
    int64_t n = 0;
    int status = r->head.status;
    r->frame = (tt_net_frame){TT_NB_CLOSE, TT_NC_SIZE, 0};
    bool bodiless = r->head_only || status == 204 || status == 304;
    if (bodiless) r->frame.mode = TT_NB_FIXED;
    else if (tt_net_header_has(blob, "transfer-encoding", "chunked")) r->frame.mode = TT_NB_CHUNKED;
    else if (tt_net_find_header(blob, "content-length", &v, &n)) {
        int64_t size = tt_net_lengths(v, n);
        if (size < 0 && r->client->style == TT_NS_HTTPX) return tt_net_fail(r, TT_NE_PROTOCOL, "bad Content-Length");
        if (size >= 0) r->frame = (tt_net_frame){TT_NB_FIXED, TT_NC_SIZE, size};
    }
    bool old = r->head.minor == 0;
    r->keep = old ? tt_net_header_has(blob, "connection", "keep-alive") : !tt_net_header_has(blob, "connection", "close");
    if (r->frame.mode == TT_NB_CLOSE) r->keep = false;
    r->phase = TT_NP_BODY;
    return TT_NET_STEP;
}

static int tt_net_head_done(tt_net_req *r, int64_t end) {
    tt_net_head_clear(&r->head);
    if (!tt_net_parse_head(r->in.ptr, end, &r->head)) {
        tt_net_head_clear(&r->head);
        return tt_net_fail(r, TT_NE_PROTOCOL, "illegal status line or header");
    }
    tt_net_put(&r->head.headers, "", 1);
    r->in_pos = end;
    tt_net_compact(&r->in, &r->in_pos);
    if (r->head.status >= 100 && r->head.status < 200) {
        tt_net_head_clear(&r->head);
        return TT_NET_STEP;
    }
    if (r->client->style != TT_NS_PLAIN) {
        const char *lines = r->head.headers.ptr;
        tt_net_cookies_read(&r->client->cookies, lines, r->url.host, r->url.target);
        tt_net_cookies_read(&r->jar, lines, r->url.host, r->url.target);
    }
    return tt_net_framing(r, r->head.headers.ptr);
}

static void tt_net_ask_tunnel(tt_net_req *r) {
    tt_net_buf place = {NULL, 0, 0};
    char port[16];
    snprintf(port, sizeof port, ":%d", r->url.port);
    tt_net_hostport(&r->url, &place);
    if (r->url.port == 443) tt_net_put_text(&place, port);
    tt_net_put(&place, "", 1);
    tt_net_put_text(&r->out, "CONNECT ");
    tt_net_put_text(&r->out, place.ptr);
    tt_net_put_text(&r->out, " HTTP/1.1\r\nHost: ");
    tt_net_put_text(&r->out, place.ptr);
    tt_net_put(&r->out, "\r\n", 2);
    tt_net_proxy_login(r, tt_net_proxy_of(r));
    tt_net_put(&r->out, "\r\n", 2);
    tt_net_clear(&place);
}

static int tt_net_tunneled(tt_net_req *r, int64_t end) {
    tt_net_head answer = {0, 0, NULL, {NULL, 0, 0}};
    char text[300];
    bool read = tt_net_parse_head(r->in.ptr, end, &answer);
    int status = read ? answer.status : 0;
    const char *lead = r->client->style == TT_NS_HTTPX ? "" : "Tunnel connection failed: ";
    snprintf(text, sizeof text, "%s%d %.200s", lead, status, read && answer.reason != NULL ? answer.reason : "");
    tt_net_head_clear(&answer);
    tt_net_rewind(r);
    if (status < 200 || status > 299) return tt_net_fail(r, TT_NE_PROXY, text);
    r->phase = TT_NP_TLS;
    return TT_NET_STEP;
}

static int tt_net_do_tunnel(tt_net_req *r) {
    if (r->out.len == 0) tt_net_ask_tunnel(r);
    int step = tt_net_push(r);
    while (step == TT_NET_STEP) {
        int64_t end = tt_net_head_end(&r->in, 0);
        if (end >= 0) return tt_net_tunneled(r, end);
        if (r->in.len > TT_NET_HEAD_MOST) return tt_net_fail(r, TT_NE_PROXY, "the answer of the proxy is too long");
        int k = tt_net_fill(r);
        if (TT_NW(k)) return TT_NW(k);
        if (k <= 0) return tt_net_fail(r, TT_NE_PROXY, "the proxy closed the connection without an answer");
        r->in.len += k;
        r->progressed = true;
    }
    return step;
}

static int tt_net_do_head(tt_net_req *r) {
    for (;;) {
        int64_t end = tt_net_head_end(&r->in, r->in_pos);
        if (end >= 0) return tt_net_head_done(r, end);
        r->in_pos = r->in.len > 3 ? r->in.len - 3 : 0;
        if (r->in.len > TT_NET_HEAD_MOST) return tt_net_fail(r, TT_NE_PROTOCOL, "Receive buffer too long");
        int k = tt_net_fill(r);
        if (TT_NW(k)) return TT_NW(k);
        if (k <= 0) return tt_net_lost(r, false, k);
        r->in.len += k;
        r->progressed = true;
    }
}

static bool tt_net_redirecting(const tt_net_req *r, const char **loc, int64_t *n) {
    int s = r->head.status;
    bool listed = s == 301 || s == 302 || s == 303 || s == 307 || s == 308;
    return r->follow && listed && tt_net_find_header(r->head.headers.ptr, "location", loc, n) && *n > 0;
}

static bool tt_net_same_origin(const tt_net_url *a, const tt_net_url *b) {
    bool kept = a->secure == b->secure || (!a->secure && b->secure && a->port == 80 && b->port == 443);
    return kept && strcmp(a->host, b->host) == 0 && (a->port == b->port || a->secure != b->secure);
}

static void tt_net_reset(tt_net_req *r) {
    tt_net_head_clear(&r->head);
    tt_net_clear(&r->raw);
    tt_net_rewind(r);
    r->frame = (tt_net_frame){0, 0, 0};
}

static bool tt_net_demotes(const tt_net_req *r) {
    int s = r->head.status;
    bool head = strcmp(r->method, "HEAD") == 0, get = strcmp(r->method, "GET") == 0;
    if (s == 303) return !head;
    if (s == 302) return !head && !get;
    return s == 301 && strcmp(r->method, "POST") == 0;
}

static int tt_net_redirect(tt_net_req *r, const char *loc, int64_t n) {
    char why[200];
    tt_net_url next;
    char *found = tt_net_locate(&r->url, loc, n);
    int kind = tt_net_url_parse(found, (int64_t)strlen(found), &next, why, sizeof why, r->client->style);
    tt_free(found);
    if (kind != TT_NE_NONE) {
        tt_net_url_clear(&next);
        return tt_net_fail(r, kind, why);
    }
    if (++r->redirects > r->max_redirects) {
        tt_net_url_clear(&next);
        return tt_net_fail(r, TT_NE_REDIRECTS, "Exceeded maximum allowed redirects.");
    }
    if (!tt_net_same_origin(&r->url, &next)) r->foreign = true;
    if (tt_net_demotes(r)) {
        tt_free(r->method);
        r->method = tt_net_dup_text("GET");
        r->body.len = 0;
        r->plain = true;
    }
    tt_net_conn_done(r);
    tt_free(r->answer);
    r->answer = NULL;
    tt_net_clear(&r->kept);
    tt_net_url_clear(&r->url);
    r->url = next;
    tt_net_reset(r);
    r->reused = r->retried = false;
    r->phase = TT_NP_START;
    return TT_NET_STEP;
}

static int tt_net_undecoded(tt_net_req *r, const char *why) {
    tt_net_clear(&r->raw);
    return tt_net_fail(r, TT_NE_DECODING, why);
}

static bool tt_net_chained(const tt_net_req *r, const char *list, int64_t n, char *why, size_t room) {
    int links = 1;
    for (int64_t i = 0; i < n; i++) links += list[i] == ',';
    snprintf(why, room, "Too many content encodings in the chain: %d > %d", links, TT_NET_LINKS_MOST);
    bool known = tt_net_has_word(list, n, "gzip") || tt_net_has_word(list, n, "deflate");
    return r->client->style == TT_NS_REQUESTS && links > TT_NET_LINKS_MOST && known && r->raw.len > 0;
}

static int tt_net_finish(tt_net_req *r) {
    const char *loc = NULL, *coding = NULL;
    int64_t n = 0, size = 0;
    if (tt_net_redirecting(r, &loc, &n)) return tt_net_redirect(r, loc, n);
    char why[200];
    bool decodes = r->client->style == TT_NS_HTTPX || r->client->style == TT_NS_REQUESTS;
    if (decodes && tt_net_find_header(r->head.headers.ptr, "content-encoding", &coding, &size)) {
        if (tt_net_chained(r, coding, size, why, sizeof why)) return tt_net_undecoded(r, why);
        if (tt_net_decode(coding, size, r->client->style == TT_NS_REQUESTS, &r->raw, why, sizeof why) != Z_OK) return tt_net_undecoded(r, why);
    }
    tt_net_conn_done(r);
    r->phase = TT_NP_DONE;
    return TT_NET_DONE;
}

static int tt_net_ended(tt_net_req *r) {
    if (r->frame.mode == TT_NB_CLOSE) return tt_net_finish(r);
    char text[200];
    if (r->frame.mode == TT_NB_CHUNKED) {
        snprintf(text, sizeof text, "peer closed connection without sending complete message body (incomplete chunked read)");
    } else {
        long long got = (long long)r->raw.len, want = got + (long long)r->frame.left;
        snprintf(text, sizeof text, "peer closed connection without sending complete message body (received %lld bytes, expected %lld)", got, want);
    }
    return tt_net_fail(r, TT_NE_PROTOCOL, text);
}

static int tt_net_overflowed(tt_net_req *r) {
    tt_net_clear(&r->raw);
    return tt_net_fail(r, TT_NE_READ, "the body of the answer does not fit in memory");
}

static int tt_net_do_body(tt_net_req *r) {
    for (;;) {
        int done = tt_net_unframe(&r->frame, &r->in, &r->in_pos, &r->raw);
        tt_net_compact(&r->in, &r->in_pos);
        if (done == TT_NB_FULL) return tt_net_overflowed(r);
        if (done < 0) return tt_net_fail(r, TT_NE_PROTOCOL, "illegal chunk header");
        if (done > 0) return tt_net_finish(r);
        int k = tt_net_fill(r);
        if (TT_NW(k)) return TT_NW(k);
        if (k == 0) return tt_net_ended(r);
        if (k < 0) return tt_net_fail_errno(r, TT_NE_READ, r->sys);
        r->in.len += k;
        r->progressed = true;
    }
}

static int tt_net_advance(tt_net_req *r) {
    for (;;) {
        int step = TT_NET_DONE;
        switch (r->phase) {
            case TT_NP_START: step = tt_net_do_start(r); break;
            case TT_NP_RESOLVE: step = tt_net_do_resolve(r); break;
            case TT_NP_CONNECT: step = tt_net_do_connect(r); break;
            case TT_NP_TUNNEL: step = tt_net_do_tunnel(r); break;
            case TT_NP_TLS: step = tt_net_do_tls(r); break;
            case TT_NP_SEND: step = tt_net_do_send(r); break;
            case TT_NP_HEAD: step = tt_net_do_head(r); break;
            case TT_NP_BODY: step = tt_net_do_body(r); break;
            default: return TT_NET_DONE;
        }
        if (step != TT_NET_STEP) return step;
    }
}

static int tt_net_fd(const tt_net_req *r) { return r->phase == TT_NP_CONNECT ? r->fd : r->conn->fd; }

static void tt_net_expired(tt_net_req *r) {
    bool connecting = r->phase <= TT_NP_TLS;
    int kind = connecting ? TT_NE_CONNECT_TIMEOUT : r->phase == TT_NP_SEND ? TT_NE_WRITE_TIMEOUT : TT_NE_READ_TIMEOUT;
    tt_net_fail(r, kind, "timed out");
}
