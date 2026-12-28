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
enum { TT_NS_PLAIN, TT_NS_HTTPX, TT_NS_REQUESTS, TT_NS_URLLIB, TT_NS_HTTPX2 };

typedef struct {
    char *scheme, *host, *target, *userinfo, *fragment;
    int port;
    bool secure;
} tt_net_url;

static void tt_net_url_clear(tt_net_url *u) {
    tt_free(u->scheme);
    tt_free(u->host);
    tt_free(u->target);
    tt_free(u->userinfo);
    tt_free(u->fragment);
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

enum { TT_NQ_PATH, TT_NQ_QUERY, TT_NQ_FRAGMENT, TT_NQ_LOGIN };

static void tt_net_part(tt_net_buf *out, const char *p, int64_t n, int style, int part) {
    static const char *const sets[][4] = {
        [TT_NS_PLAIN] = {"", "", "", ""},
        [TT_NS_HTTPX] = {"\"<>`{}", "\"<>", "\"<>`", "\"#<>?`{}/;=@[\\]^|"},
        [TT_NS_REQUESTS] = {"\"<>[\\]^`{|}", "\"<>[\\]^`{|}", "\"#<>[\\]^`{|}", "\"#<>@[\\]^`{|}"},
        [TT_NS_URLLIB] = {"", "", "", ""},
        [TT_NS_HTTPX2] = {"\"<>`{}", "\"<>", "\"<>`", "\"#<>?`{}/;=@[\\]^|"},
    };
    tt_net_quote(out, p, n, sets[style][part]);
}

static void tt_net_target(tt_net_buf *out, const char *p, int64_t n, int style) {
    const char *query = n > 0 ? memchr(p, '?', (size_t)n) : NULL;
    int64_t path = query != NULL ? query - p : n;
    tt_net_part(out, p, path, style, TT_NQ_PATH);
    tt_net_part(out, p + path, n - path, style, TT_NQ_QUERY);
}

static char *tt_net_fragment(const char *p, int64_t n, int style) {
    if (n < 2) return NULL;
    tt_net_buf out = {NULL, 0, 0};
    tt_net_put(&out, "#", 1);
    tt_net_part(&out, p + 1, n - 1, style, TT_NQ_FRAGMENT);
    return tt_net_take_text(&out);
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
    tt_net_target(&target, s + stop, end - stop, style);
    u->target = tt_net_take_text(&target);
    u->fragment = tt_net_fragment(s + end, n - end, style);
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

static void tt_net_place(const tt_net_url *u, tt_net_buf *out, int style) {
    tt_net_put_text(out, u->scheme);
    tt_net_put(out, "://", 3);
    if (u->userinfo != NULL && u->userinfo[0] != 0) {
        tt_net_part(out, u->userinfo, (int64_t)strlen(u->userinfo), style, TT_NQ_LOGIN);
        tt_net_put(out, "@", 1);
    }
    tt_net_hostport(u, out);
}

static void tt_net_dots(tt_net_buf *path, bool joined) {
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
        bool dropped = joined && size == 0 && end < tail;
        if (!dot && !up && !dropped) tt_net_put(&out, path->ptr + i, end - i);
        if ((dot || up) && end == tail) tt_net_put(&out, "/", 1);
        i = end;
    }
    tt_net_put(&out, path->ptr + tail, path->len - tail);
    tt_net_clear(path);
    *path = out;
}

static char *tt_net_locate(const tt_net_url *base, const char *loc, int64_t n, int style) {
    tt_net_buf out = {NULL, 0, 0};
    int64_t lead = (int64_t)strcspn(loc, ":/?#");
    if (lead + 2 < n && loc[lead] == ':' && loc[lead + 1] == '/') {
        tt_net_put(&out, loc, n);
        return tt_net_take_text(&out);
    }
    if (n >= 2 && loc[0] == '/' && loc[1] == '/') {
        tt_net_put_text(&out, base->scheme);
        tt_net_put(&out, ":", 1);
        tt_net_put(&out, loc, n);
        return tt_net_take_text(&out);
    }
    tt_net_place(base, &out, style);
    bool rooted = loc[0] == '/', beside = loc[0] == '?' || loc[0] == '#';
    int64_t size = (int64_t)strcspn(base->target, loc[0] == '#' ? "" : "?");
    while (!beside && size > 0 && base->target[size - 1] != '/') size--;
    tt_net_buf path = {NULL, 0, 0};
    if (!rooted) tt_net_put(&path, base->target, size);
    tt_net_put(&path, loc, n);
    if (!beside) tt_net_dots(&path, !rooted);
    tt_net_put(&out, path.ptr, path.len);
    tt_net_clear(&path);
    return tt_net_take_text(&out);
}

static bool tt_net_alike(const char *a, const char *b) {
    return a == NULL || b == NULL ? a == b : strcmp(a, b) == 0;
}

static char *tt_net_twin(const char *text) { return text != NULL ? tt_net_dup_text(text) : NULL; }

static void tt_net_url_copy(tt_net_url *to, const tt_net_url *u) {
    *to = (tt_net_url){.port = u->port, .secure = u->secure};
    to->scheme = tt_net_twin(u->scheme);
    to->host = tt_net_twin(u->host);
    to->target = tt_net_twin(u->target);
    to->userinfo = tt_net_twin(u->userinfo);
    to->fragment = tt_net_twin(u->fragment);
}
