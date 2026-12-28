typedef struct {
    const char *text;
    int64_t len;
    int size, bits;
    unsigned char address[16];
} tt_trusted;

typedef struct {
    tt_str host;
    int64_t port;
} tt_forwarded;

static struct {
    bool always;
    tt_str given;
    tt_trusted *items;
    int64_t count;
} tt_proxies;

static tt_str tt_proxy_strip(const char *p, int64_t n) {
    while (n > 0 && (p[0] == ' ' || p[0] == '\t')) {
        p++;
        n--;
    }
    while (n > 0 && (p[n - 1] == ' ' || p[n - 1] == '\t')) n--;
    return tt_ascii_view(p, n);
}

static int tt_proxy_address(const char *p, int64_t n, unsigned char *out) {
    char text[INET6_ADDRSTRLEN];
    if (n <= 0 || n >= (int64_t)sizeof text) return 0;
    memcpy(text, p, (size_t)n);
    text[n] = 0;
    if (inet_pton(AF_INET, text, out) == 1) return 32;
    return inet_pton(AF_INET6, text, out) == 1 ? 128 : 0;
}

static bool tt_proxy_bit(const unsigned char *address, int at) { return (address[at / 8] >> (7 - at % 8)) & 1; }

static bool tt_proxy_clear(const unsigned char *address, int from, int size) {
    while (from < size && !tt_proxy_bit(address, from)) from++;
    return from >= size;
}

static int tt_proxy_bits(const char *p, int64_t n, int size) {
    unsigned char mask[16];
    int64_t bits = tt_http_digits(p, n);
    int ones = 0;
    if (bits >= 0) return bits <= size ? (int)bits : -1;
    if (size != 32 || tt_proxy_address(p, n, mask) != 32) return -1;
    while (ones < 32 && tt_proxy_bit(mask, ones)) ones++;
    return tt_proxy_clear(mask, ones, 32) ? ones : -1;
}

static void tt_proxy_add(tt_str entry) {
    tt_trusted t = {.text = entry.ptr, .len = entry.len};
    int64_t host = 0;
    while (host < entry.len && entry.ptr[host] != '/') host++;
    t.size = t.bits = tt_proxy_address(entry.ptr, host, t.address);
    if (host < entry.len) t.bits = tt_proxy_bits(entry.ptr + host + 1, entry.len - host - 1, t.size);
    if (t.bits < 0 || !tt_proxy_clear(t.address, t.bits, t.size)) t.size = 0;
    tt_proxies.items[tt_proxies.count++] = t;
}

static void tt_proxy_begin(void) {
    const char *given = getenv("FORWARDED_ALLOW_IPS");
    if (given == NULL) given = "127.0.0.1,::1";
    tt_str all = tt_outside_said(given);
    int64_t most = 1, start = 0;
    for (int64_t i = 0; i < all.len; i++) most += all.ptr[i] == ',';
    tt_proxies.always = strcmp(given, "*") == 0;
    tt_proxies.given = all;
    tt_proxies.items = tt_alloc((size_t)tt_size(0, most, (int64_t)sizeof(tt_trusted)));
    tt_proxies.count = 0;
    for (int64_t i = 0; i <= all.len; i++) {
        if (i < all.len && all.ptr[i] != ',') continue;
        tt_proxy_add(tt_proxy_strip(all.ptr + start, i - start));
        start = i + 1;
    }
}

static void tt_proxy_end(void) {
    tt_free(tt_proxies.items);
    tt_drop_str(&tt_proxies.given);
    tt_proxies.items = NULL;
    tt_proxies.count = 0;
}

static bool tt_proxy_holds(const tt_trusted *t, const unsigned char *address) {
    for (int i = 0; i < t->bits; i++)
        if (tt_proxy_bit(t->address, i) != tt_proxy_bit(address, i)) return false;
    return true;
}

static bool tt_proxy_trusted(tt_str host) {
    unsigned char address[16];
    if (tt_proxies.always) return true;
    int size = tt_proxy_address(host.ptr, host.len, address);
    for (int64_t i = 0; host.len > 0 && i < tt_proxies.count; i++) {
        const tt_trusted *t = &tt_proxies.items[i];
        if (t->size != size) continue;
        if (size > 0 && tt_proxy_holds(t, address)) return true;
        if (size == 0 && t->len == host.len && memcmp(t->text, host.ptr, (size_t)host.len) == 0) return true;
    }
    return false;
}

static tt_forwarded tt_proxy_bracketed(tt_str value, int64_t close) {
    tt_str host = tt_ascii_view(value.ptr + 1, close - 1);
    if (close + 1 == value.len) return (tt_forwarded){host, 0};
    if (value.ptr[close + 1] != ':') return (tt_forwarded){value, 0};
    int64_t port = tt_http_digits(value.ptr + close + 2, value.len - close - 2);
    return (tt_forwarded){host, port < 0 ? 0 : port};
}

static tt_forwarded tt_proxy_split(tt_str value) {
    int64_t colon = -1, colons = 0;
    bool bracket = value.len > 0 && value.ptr[0] == '[';
    for (int64_t i = 0; i < value.len; i++) {
        if (bracket && value.ptr[i] == ']') return tt_proxy_bracketed(value, i);
        if (value.ptr[i] != ':') continue;
        colon = i;
        colons++;
    }
    int64_t port = !bracket && colons == 1 ? tt_http_digits(value.ptr + colon + 1, value.len - colon - 1) : -1;
    if (port < 0) return (tt_forwarded){value, 0};
    return (tt_forwarded){tt_ascii_view(value.ptr, colon), port};
}

static tt_forwarded tt_proxy_client(const tt_request *r) {
    tt_forwarded found = {tt_no_str(), 0};
    for (int64_t at = r->header_count; at-- > 0;) {
        const tt_header *h = &r->headers[at];
        if (!tt_http_named(h, "x-forwarded-for")) continue;
        for (int64_t start, end = h->value.len; end >= 0; end = start - 1) {
            start = end;
            while (start > 0 && h->value.ptr[start - 1] != ',') start--;
            found = tt_proxy_split(tt_proxy_strip(h->value.ptr + start, end - start));
            if (!tt_proxy_trusted(found.host)) return found;
        }
    }
    return found;
}

static const char *tt_proxy_scheme(const tt_request *r) {
    static const char *const schemes[] = {"http", "https", "ws", "wss"};
    int64_t at = r->header_count - 1;
    while (at >= 0 && !tt_http_named(&r->headers[at], "x-forwarded-proto")) at--;
    if (at < 0) return NULL;
    tt_str value = tt_proxy_strip(r->headers[at].value.ptr, r->headers[at].value.len);
    for (size_t i = 0; i < sizeof schemes / sizeof schemes[0]; i++) {
        size_t n = strlen(schemes[i]);
        if ((size_t)value.len == n && memcmp(value.ptr, schemes[i], n) == 0) return schemes[i];
    }
    return NULL;
}

static void tt_proxy_apply(tt_request *r) {
    if (!tt_proxy_trusted(r->client_host)) return;
    const char *scheme = tt_proxy_scheme(r);
    tt_forwarded client = tt_proxy_client(r);
    if (scheme) r->scheme = tt_ascii_view(scheme, (int64_t)strlen(scheme));
    if (client.host.len == 0) return;
    r->client_host = client.host;
    r->client_port = client.port;
}

static tt_str tt_request_scheme(const tt_request *r) {
    if (r->ws == NULL || r->scheme.ptr[0] != 'h') return r->scheme;
    return r->scheme.len == 5 ? tt_ascii_view("wss", 3) : tt_ascii_view("ws", 2);
}

static bool tt_host_letters(const char *p, int64_t n, const char *also) {
    for (int64_t i = 0; i < n; i++)
        if (!tt_isalnum((unsigned char)p[i]) && (p[i] == 0 || strchr(also, p[i]) == NULL)) return false;
    return n > 0;
}

static bool tt_host_boxed(const char *p, int64_t n) {
    unsigned char address[16];
    int64_t dot = 1;
    if (n > 0 && p[0] != 'v') return tt_host_letters(p, n, ":.") && tt_proxy_address(p, n, address) == 128;
    while (dot < n && tt_isxdigit((unsigned char)p[dot])) dot++;
    return dot > 1 && dot < n && p[dot] == '.' && tt_host_letters(p + dot + 1, n - dot - 1, "._~!$&'()*+,;=:-");
}

static int64_t tt_host_size(const tt_str *header, int64_t *port) {
    const char *p = header->ptr;
    int64_t n = header->len, end = 0;
    bool boxed = n > 0 && p[0] == '[';
    while (end < n && p[end] != (boxed ? ']' : ':')) end++;
    if (boxed && end == n) return -1;
    end += boxed;
    if (!(boxed ? tt_host_boxed(p + 1, end - 2) : tt_host_letters(p, end, "._~%!$&'()*+,;=-"))) return -1;
    if (end < n && (p[end] != ':' || end + 1 == n)) return -1;
    *port = 0;
    for (int64_t i = end + 1; i < n; i++) {
        if (!tt_isdigit((unsigned char)p[i])) return -1;
        if (*port <= 65535) *port = *port * 10 + (p[i] - '0');
    }
    return end;
}
