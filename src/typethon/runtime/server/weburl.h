enum { TT_WU_OK, TT_WU_EMPTY, TT_WU_EMPTY_HOST, TT_WU_IDNA, TT_WU_PORT, TT_WU_IPV4, TT_WU_IPV6, TT_WU_CHAR, TT_WU_RELATIVE, TT_WU_BASELESS };

static const char *const tt_wurl_messages[] = {
    [TT_WU_OK] = "",
    [TT_WU_EMPTY] = "input is empty",
    [TT_WU_EMPTY_HOST] = "empty host",
    [TT_WU_IDNA] = "invalid international domain name",
    [TT_WU_PORT] = "invalid port number",
    [TT_WU_IPV4] = "invalid IPv4 address",
    [TT_WU_IPV6] = "invalid IPv6 address",
    [TT_WU_CHAR] = "invalid domain character",
    [TT_WU_RELATIVE] = "relative URL without a base",
    [TT_WU_BASELESS] = "a cannot-be-a-base URL doesn\xe2\x80\x99t have a host to set",
};

enum { TT_WS_C0, TT_WS_FRAGMENT, TT_WS_QUERY, TT_WS_SPECIAL_QUERY, TT_WS_PATH, TT_WS_USERINFO };

static const char *const tt_wurl_sets[] = {
    [TT_WS_C0] = "",
    [TT_WS_FRAGMENT] = " \"<>`",
    [TT_WS_QUERY] = " \"#<>",
    [TT_WS_SPECIAL_QUERY] = " \"#<>'",
    [TT_WS_PATH] = " \"<>`#?{}",
    [TT_WS_USERINFO] = " \"<>`#?{}/:;=@[\\]^|",
};

typedef struct {
    const char *p;
    int64_t n;
} tt_wslice;

typedef struct {
    tt_wslice schemes[32], default_host, default_path;
    int64_t count, max_length, default_port;
    bool multi, host_required;
} tt_wrules;

typedef struct {
    tt_text out;
    int64_t scheme_end, user_start, user_end, pass_start, pass_end, host_start, host_end, port_end;
    int64_t path_start, path_end, query_start, frag_start;
    bool special, file, missing_host, baseless;
} tt_wurl;

static int64_t tt_wnumber(const char *p, int64_t n) {
    int64_t v = 0;
    for (int64_t i = 0; i < n && v < (INT64_MAX - 9) / 10; i++) v = v * 10 + (p[i] - '0');
    return v;
}

static void tt_wrules_schemes(tt_wrules *r, const char *p, int64_t n) {
    int64_t from = 0;
    for (int64_t i = 0; i <= n; i++) {
        if (i < n && p[i] != ',') continue;
        if (r->count < 32) r->schemes[r->count++] = (tt_wslice){p + from, i - from};
        from = i + 1;
    }
}

static void tt_wrules_read(const tt_str *spec, tt_wrules *r) {
    *r = (tt_wrules){.max_length = -1, .default_port = -1};
    for (int64_t i = 0, end; i < spec->len; i = end + 1) {
        end = i;
        while (end < spec->len && spec->ptr[end] != '\n') end++;
        const char *v = spec->ptr + i + 1;
        int64_t n = end - i - 1;
        char key = spec->ptr[i];
        if (key == 'm') r->multi = true;
        else if (key == 'h') r->host_required = true;
        else if (key == 'x') r->max_length = tt_wnumber(v, n);
        else if (key == 'P') r->default_port = tt_wnumber(v, n);
        else if (key == 'H') r->default_host = (tt_wslice){v, n};
        else if (key == 'D') r->default_path = (tt_wslice){v, n};
        else if (key == 's') tt_wrules_schemes(r, v, n);
    }
}

static bool tt_wurl_is(const char *p, int64_t n, const char *word) {
    return n == (int64_t)strlen(word) && memcmp(p, word, (size_t)n) == 0;
}

static bool tt_wurl_special(const char *p, int64_t n) {
    static const char *const names[] = {"http", "https", "ws", "wss", "ftp", "file"};
    for (int i = 0; i < 6; i++)
        if (tt_wurl_is(p, n, names[i])) return true;
    return false;
}

static int64_t tt_wurl_known_port(const char *p, int64_t n) {
    static const char *const names[] = {"http", "https", "ws", "wss", "ftp"};
    static const int64_t ports[] = {80, 443, 80, 443, 21};
    for (int i = 0; i < 5; i++)
        if (tt_wurl_is(p, n, names[i])) return ports[i];
    return -1;
}

static bool tt_wurl_encodes(int set, unsigned char c) {
    return c < 0x20 || c > 0x7E || (set != TT_WS_C0 && strchr(tt_wurl_sets[set], c) != NULL);
}

static void tt_wurl_encode(tt_text *o, const char *p, int64_t n, int set) {
    static const char hex[] = "0123456789ABCDEF";
    for (int64_t i = 0; i < n; i++) {
        unsigned char c = (unsigned char)p[i];
        char coded[3] = {'%', hex[c >> 4], hex[c & 15]};
        if (tt_wurl_encodes(set, c)) tt_text_put(o, coded, 3);
        else tt_text_put(o, p + i, 1);
    }
}

static void tt_wurl_decode(const char *p, int64_t n, tt_text *out) {
    for (int64_t i = 0; i < n; i++) {
        char c = p[i];
        if (c == '%' && i + 2 < n && tt_hex_digit((unsigned char)p[i + 1]) >= 0 && tt_hex_digit((unsigned char)p[i + 2]) >= 0) {
            c = (char)(tt_hex_digit((unsigned char)p[i + 1]) * 16 + tt_hex_digit((unsigned char)p[i + 2]));
            i += 2;
        }
        tt_text_put(out, &c, 1);
    }
}

static int64_t tt_wurl_dot_count(const char *p, int64_t n) {
    int64_t i = 0, dots = 0;
    while (i < n) {
        if (p[i] == '.') i++;
        else if (i + 2 < n && p[i] == '%' && p[i + 1] == '2' && (p[i + 2] == 'e' || p[i + 2] == 'E')) i += 3;
        else return -1;
        dots++;
    }
    return dots;
}

static void tt_wurl_pop(tt_wurl *u) {
    size_t at = u->out.len;
    while (at > (size_t)u->path_start && u->out.ptr[at - 1] != '/') at--;
    if (at > (size_t)u->path_start) at--;
    u->out.len = at;
}

static bool tt_wurl_slash(char c, bool special) { return c == '/' || (special && c == '\\'); }

static void tt_wurl_path(tt_wurl *u, const char *p, int64_t n) {
    int64_t i = n > 0 && tt_wurl_slash(p[0], u->special) ? 1 : 0;
    for (;;) {
        int64_t end = i;
        while (end < n && !tt_wurl_slash(p[end], u->special)) end++;
        int64_t dots = tt_wurl_dot_count(p + i, end - i);
        bool last = end >= n;
        if (dots == 2) tt_wurl_pop(u);
        if ((dots == 1 || dots == 2) && last) tt_text_put(&u->out, "/", 1);
        if (dots != 1 && dots != 2) {
            tt_text_put(&u->out, "/", 1);
            tt_wurl_encode(&u->out, p + i, end - i, TT_WS_PATH);
        }
        if (last) break;
        i = end + 1;
    }
}

static uint32_t tt_wurl_fold(uint32_t c) {
    if (c < 0x80) return c >= 'A' && c <= 'Z' ? c + 32 : c;
    int64_t rows = TT_LEN(tt_wurl_lower) / 2, i = tt_lower_bound(tt_wurl_lower, rows, 2, c);
    return i < rows && tt_wurl_lower[2 * i] == c ? tt_wurl_lower[2 * i + 1] : c;
}

static bool tt_wurl_ignored(uint32_t c) {
    return c == 0xAD || c == 0x34F || (c >= 0x180B && c <= 0x180F && c != 0x180E) || c == 0x200B || c == 0x2060 ||
           c == 0x2064 || (c >= 0xFE00 && c <= 0xFE0F) || c == 0xFEFF || (c >= 0xE0100 && c <= 0xE01EF);
}

static tt_str tt_wurl_mapped(const char *p, int64_t n) {
    tt_str host = tt_str_view(p, n), apart = tt_ucd_normalize(&host, true, false, 0);
    tt_text low = {0};
    for (int64_t i = 0, w; i < apart.len; i += w) {
        char buf[4];
        uint32_t c = tt_wurl_fold(tt_char_at(&apart, i, &w));
        if (tt_wurl_ignored(c)) continue;
        tt_text_put(&low, buf, (size_t)tt_json_utf8_put(buf, c == 0x3002 ? '.' : c));
    }
    tt_drop_str(&apart);
    tt_str folded = tt_text_str(&low), made = tt_ucd_normalize(&folded, true, true, 0);
    tt_drop_str(&folded);
    return made;
}

static bool tt_wurl_forbidden(uint32_t c) {
    return c < 0x20 || c == 0x7F || (c >= 0x80 && c < 0xA0) || (c < 0x80 && strchr(" #%/:<>?@[\\]^|", (int)c) != NULL);
}

static uint32_t *tt_wurl_points(int64_t n) { return tt_alloc((size_t)tt_size(0, n + 1, 4)); }

static uint32_t tt_wurl_adapt(uint32_t delta, uint32_t points, bool first) {
    delta = first ? delta / 700 : delta / 2;
    delta += delta / points;
    uint32_t k = 0;
    while (delta > 455) {
        delta /= 35;
        k += 36;
    }
    return k + 36 * delta / (delta + 38);
}

static uint32_t tt_wurl_threshold(uint32_t k, uint32_t bias) { return k <= bias ? 1 : k >= bias + 26 ? 26 : k - bias; }

static char tt_wurl_digit(uint32_t d) { return (char)(d < 26 ? 'a' + d : '0' + (d - 26)); }

static bool tt_wurl_puny_encode(const uint32_t *cp, int64_t count, tt_text *out) {
    uint32_t n = 128, delta = 0, bias = 72;
    int64_t basic = 0, done;
    for (int64_t i = 0; i < count; i++) {
        char c = (char)cp[i];
        if (cp[i] < 0x80) {
            tt_text_put(out, &c, 1);
            basic++;
        }
    }
    if (basic > 0) tt_text_put(out, "-", 1);
    for (done = basic; done < count;) {
        uint32_t m = UINT32_MAX;
        for (int64_t i = 0; i < count; i++)
            if (cp[i] >= n && cp[i] < m) m = cp[i];
        if ((uint64_t)(m - n) * (uint64_t)(done + 1) > UINT32_MAX - delta) return false;
        delta += (m - n) * (uint32_t)(done + 1);
        n = m;
        for (int64_t i = 0; i < count; i++) {
            if (cp[i] < n) delta++;
            if (cp[i] != n) continue;
            uint32_t q = delta;
            for (uint32_t k = 36;; k += 36) {
                uint32_t t = tt_wurl_threshold(k, bias);
                if (q < t) break;
                char d = tt_wurl_digit(t + (q - t) % (36 - t));
                tt_text_put(out, &d, 1);
                q = (q - t) / (36 - t);
            }
            char last = tt_wurl_digit(q);
            tt_text_put(out, &last, 1);
            bias = tt_wurl_adapt(delta, (uint32_t)(done + 1), done == basic);
            delta = 0;
            done++;
        }
        delta++;
        n++;
    }
    return true;
}

static int tt_wurl_puny_value(char c) {
    if (c >= '0' && c <= '9') return c - '0' + 26;
    if (c >= 'a' && c <= 'z') return c - 'a';
    return c >= 'A' && c <= 'Z' ? c - 'A' : -1;
}

static bool tt_wurl_puny_number(const char *p, int64_t n, int64_t *at, uint32_t *i, uint32_t bias) {
    uint32_t w = 1;
    for (uint32_t k = 36;; k += 36) {
        int digit = *at < n ? tt_wurl_puny_value(p[(*at)++]) : -1;
        if (digit < 0 || (uint32_t)digit > (UINT32_MAX - *i) / w) return false;
        *i += (uint32_t)digit * w;
        uint32_t room = tt_wurl_threshold(k, bias);
        if ((uint32_t)digit < room) return true;
        if (w > UINT32_MAX / (36 - room)) return false;
        w *= 36 - room;
    }
}

static bool tt_wurl_puny_decode(const char *p, int64_t n, tt_text *out) {
    uint32_t *cp = tt_wurl_points(n);
    int64_t count = 0, at = 0;
    for (int64_t i = 0; i < n; i++)
        if (p[i] == '-') at = i;
    for (int64_t i = 0; i < at; i++) {
        if ((unsigned char)p[i] >= 0x80) {
            tt_free(cp);
            return false;
        }
        cp[count++] = (uint32_t)(unsigned char)p[i];
    }
    uint32_t value = 128, i = 0, bias = 72;
    at = at > 0 ? at + 1 : 0;
    bool ok = true;
    while (ok && at < n) {
        uint32_t old = i;
        ok = tt_wurl_puny_number(p, n, &at, &i, bias);
        uint32_t points = (uint32_t)count + 1;
        ok = ok && i / points <= UINT32_MAX - value;
        if (!ok) break;
        bias = tt_wurl_adapt(i - old, points, old == 0);
        value += i / points;
        i %= points;
        memmove(cp + i + 1, cp + i, sizeof(uint32_t) * (size_t)(count - i));
        cp[i++] = value;
        count++;
    }
    for (int64_t k = 0; ok && k < count; k++) {
        char buf[4];
        ok = cp[k] <= 0x10FFFF && (cp[k] < 0xD800 || cp[k] > 0xDFFF);
        if (!ok) break;
        int w = tt_json_utf8_put(buf, cp[k]);
        tt_text_put(out, buf, (size_t)w);
    }
    tt_free(cp);
    return ok;
}

static bool tt_wurl_label(const uint32_t *cp, int64_t n, tt_text *out) {
    bool ascii = true;
    for (int64_t i = 0; i < n; i++) ascii = ascii && cp[i] < 0x80;
    if (!ascii) {
        tt_text_put(out, "xn--", 4);
        return tt_wurl_puny_encode(cp, n, out);
    }
    for (int64_t i = 0; i < n; i++) {
        char c = (char)cp[i];
        tt_text_put(out, &c, 1);
    }
    return true;
}

static bool tt_wurl_hides_dot(uint32_t c) {
    uint32_t parts[18];
    if (c < 0x80 || c == 0xFF0E || tt_ucd_spread(c, true, NULL) > TT_LEN(parts)) return false;
    int64_t n = tt_ucd_spread(c, true, parts), i = 0;
    while (i < n && parts[i] != '.') i++;
    return i < n;
}

static bool tt_wurl_host_text(const char *p, int64_t n) {
    int64_t i = 0, w = 1;
    for (; w > 0 && i < n; i += w) {
        w = tt_json_utf8_length((const unsigned char *)p + i, n - i);
        if (w > 0 && tt_wurl_hides_dot(tt_utf8_decode(p + i, w))) return false;
    }
    return w > 0;
}

static int tt_wurl_to_ascii(const char *p, int64_t n, tt_text *out) {
    if (!tt_wurl_host_text(p, n)) return TT_WU_IDNA;
    tt_str host = tt_wurl_mapped(p, n);
    uint32_t *cp = tt_wurl_points(host.chars);
    int64_t count = 0;
    int err = TT_WU_OK;
    for (int64_t i = 0, w; err == TT_WU_OK && i < host.len; i += w) {
        uint32_t c = tt_char_at(&host, i, &w);
        if (tt_wurl_forbidden(c)) err = TT_WU_IDNA;
        else if (c != '.') cp[count++] = c;
        else if (!tt_wurl_label(cp, count, out)) err = TT_WU_IDNA;
        else tt_text_put(out, ".", 1);
        if (c == '.') count = 0;
    }
    if (err == TT_WU_OK && !tt_wurl_label(cp, count, out)) err = TT_WU_IDNA;
    tt_free(cp);
    tt_drop_str(&host);
    return err;
}

static bool tt_wurl_digits(const char *p, int64_t n) {
    for (int64_t i = 0; i < n; i++)
        if ((unsigned char)(p[i] - '0') > 9) return false;
    return n > 0;
}

static bool tt_wurl_ends_in_number(const char *p, int64_t n) {
    if (n > 0 && p[n - 1] == '.') n--;
    int64_t at = n;
    while (at > 0 && p[at - 1] != '.') at--;
    if (tt_wurl_digits(p + at, n - at)) return true;
    if (n - at < 2 || p[at] != '0' || (p[at + 1] != 'x' && p[at + 1] != 'X')) return false;
    for (int64_t i = at + 2; i < n; i++)
        if (tt_hex_digit((unsigned char)p[i]) < 0) return false;
    return true;
}

static bool tt_wurl_ipv4_part(const char *p, int64_t n, uint64_t *out) {
    int base = 10;
    int64_t at = 0;
    if (n >= 2 && p[0] == '0' && (p[1] == 'x' || p[1] == 'X')) base = 16, at = 2;
    else if (n >= 2 && p[0] == '0') base = 8, at = 1;
    uint64_t v = 0;
    if (n == 0) return false;
    for (; at < n; at++) {
        int d = tt_hex_digit((unsigned char)p[at]);
        if (d < 0 || d >= base || v > (UINT64_MAX >> 8) / 16) return false;
        v = v * (uint64_t)base + (uint64_t)d;
    }
    *out = v;
    return true;
}

static bool tt_wurl_ipv4(const char *p, int64_t n, tt_text *out) {
    uint64_t parts[5] = {0}, last = 0;
    int64_t count = 0, from = 0;
    for (int64_t i = 0; i <= n; i++) {
        if (i < n && p[i] != '.') continue;
        if (i == n && i == from && count > 0) break;
        if (count == 4 || !tt_wurl_ipv4_part(p + from, i - from, &parts[count])) return false;
        count++;
        from = i + 1;
    }
    last = parts[count - 1];
    for (int64_t i = 0; i + 1 < count; i++)
        if (parts[i] > 255) return false;
    if (last >= ((uint64_t)1 << (8 * (5 - count)))) return false;
    for (int64_t i = 0; i + 1 < count; i++) last += parts[i] << (8 * (3 - i));
    char text[20];
    int w = snprintf(text, sizeof text, "%u.%u.%u.%u", (unsigned)(last >> 24), (unsigned)(last >> 16 & 255),
                     (unsigned)(last >> 8 & 255), (unsigned)(last & 255));
    tt_text_put(out, text, (size_t)w);
    return true;
}

static bool tt_wurl_embedded_v4(const char *p, int64_t n, int64_t *at, uint16_t *piece) {
    int seen = 0;
    while (*at < n) {
        int value = -1;
        if (seen > 0 && (p[*at] != '.' || seen >= 4)) return false;
        if (seen > 0) (*at)++;
        if (*at >= n || p[*at] < '0' || p[*at] > '9') return false;
        while (*at < n && p[*at] >= '0' && p[*at] <= '9') {
            if (value == 0) return false;
            value = (value < 0 ? 0 : value * 10) + (p[(*at)++] - '0');
            if (value > 255) return false;
        }
        *piece = (uint16_t)(*piece * 256 + value);
        if (++seen % 2 == 0) piece++;
    }
    return seen == 4;
}

static bool tt_wurl_ipv6_group(const char *p, int64_t n, int64_t *at, uint16_t *value) {
    int64_t len = 0;
    uint32_t v = 0;
    while (len < 4 && *at < n && tt_hex_digit((unsigned char)p[*at]) >= 0) v = v * 16 + (uint32_t)tt_hex_digit((unsigned char)p[(*at)++]), len++;
    *value = (uint16_t)v;
    return len > 0;
}

static bool tt_wurl_ipv6_scan(const char *p, int64_t n, uint16_t *a, int64_t *pieces, int64_t *compress) {
    int64_t at = 0, piece = 0;
    *compress = -1;
    if (n > 0 && p[0] == ':') {
        if (n < 2 || p[1] != ':') return false;
        at = 2, piece = 1, *compress = 1;
    }
    while (at < n) {
        if (piece == 8) return false;
        if (p[at] == ':') {
            if (*compress >= 0) return false;
            at++, piece++, *compress = piece;
            continue;
        }
        int64_t start = at;
        bool group = tt_wurl_ipv6_group(p, n, &at, &a[piece]);
        if (at < n && p[at] == '.') {
            at = start;
            a[piece] = 0;
            if (!group || piece > 6 || !tt_wurl_embedded_v4(p, n, &at, &a[piece])) return false;
            piece += 2;
            break;
        }
        if (at < n && p[at] == ':') {
            if (++at >= n) return false;
        } else if (at < n || !group) {
            return false;
        }
        piece++;
    }
    *pieces = piece;
    return true;
}

static bool tt_wurl_ipv6_parse(const char *p, int64_t n, uint16_t *a) {
    int64_t piece = 0, compress = -1;
    memset(a, 0, 8 * sizeof(uint16_t));
    if (!tt_wurl_ipv6_scan(p, n, a, &piece, &compress)) return false;
    if (compress < 0) return piece == 8;
    int64_t swaps = piece - compress;
    for (piece = 7; piece != 0 && swaps > 0; piece--, swaps--) {
        uint16_t held = a[piece];
        a[piece] = a[compress + swaps - 1];
        a[compress + swaps - 1] = held;
    }
    return true;
}

static void tt_wurl_ipv6_put(const uint16_t *a, tt_text *out) {
    int64_t best = -1, best_len = 1;
    for (int64_t i = 0; i < 8; i++) {
        int64_t len = 0;
        while (i + len < 8 && a[i + len] == 0) len++;
        if (len > best_len) best = i, best_len = len;
        i += len;
    }
    tt_text_put(out, "[", 1);
    for (int64_t i = 0; i < 8; i++) {
        char text[8];
        if (i == best) {
            tt_text_put(out, "::", 2);
            i += best_len - 1;
            continue;
        }
        if (i > 0 && !(best >= 0 && i == best + best_len)) tt_text_put(out, ":", 1);
        tt_text_put(out, text, (size_t)snprintf(text, sizeof text, "%x", a[i]));
    }
    tt_text_put(out, "]", 1);
}

static int tt_wurl_opaque_host(const char *p, int64_t n, tt_text *out) {
    for (int64_t i = 0; i < n; i++)
        if (strchr(" #/:<>?@[\\]^|", p[i]) != NULL && p[i] != 0) return TT_WU_CHAR;
    tt_wurl_encode(out, p, n, TT_WS_C0);
    return TT_WU_OK;
}

static int tt_wurl_domain_host(const char *p, int64_t n, tt_text *out) {
    tt_text decoded = {0}, ascii = {0};
    tt_wurl_decode(p, n, &decoded);
    int err = tt_wurl_to_ascii(decoded.ptr, (int64_t)decoded.len, &ascii);
    if (err == TT_WU_OK && ascii.len == 0) err = TT_WU_EMPTY_HOST;
    if (err == TT_WU_OK && tt_wurl_ends_in_number(ascii.ptr, (int64_t)ascii.len))
        err = tt_wurl_ipv4(ascii.ptr, (int64_t)ascii.len, out) ? TT_WU_OK : TT_WU_IPV4;
    else if (err == TT_WU_OK) tt_text_put(out, ascii.ptr, ascii.len);
    tt_free(decoded.ptr);
    tt_free(ascii.ptr);
    return err;
}

static int tt_wurl_ip_literal(const char *p, int64_t n, tt_text *out) {
    uint16_t a[8];
    if (p[n - 1] != ']' || !tt_wurl_ipv6_parse(p + 1, n - 2, a)) return TT_WU_IPV6;
    tt_wurl_ipv6_put(a, out);
    return TT_WU_OK;
}

static int tt_wurl_domain_or_ip(const char *p, int64_t n, tt_text *out) {
    return p[0] == '[' ? tt_wurl_ip_literal(p, n, out) : tt_wurl_domain_host(p, n, out);
}

static int tt_wurl_host(tt_wurl *u, const char *p, int64_t n, tt_text *out) {
    if (u->special || p[0] == '[') return tt_wurl_domain_or_ip(p, n, out);
    return tt_wurl_opaque_host(p, n, out);
}

static int tt_wurl_port(tt_wurl *u, const char *p, int64_t n, int64_t *port) {
    if (n > 0 && !tt_wurl_digits(p, n)) return TT_WU_PORT;
    int64_t v = 0;
    for (int64_t i = 0; i < n && v <= 65535; i++) v = v * 10 + (p[i] - '0');
    if (v > 65535) return TT_WU_PORT;
    *port = n == 0 || v == tt_wurl_known_port(u->out.ptr, u->scheme_end) ? -1 : v;
    return TT_WU_OK;
}

static int64_t tt_wurl_port_at(const char *p, int64_t n) {
    int64_t at = n;
    if (n > 0 && p[0] == '[') {
        at = 0;
        while (at < n && p[at] != ']') at++;
        return at + 1 < n && p[at + 1] == ':' ? at + 1 : n;
    }
    for (int64_t i = 0; i < n; i++)
        if (p[i] == ':') return i;
    return at;
}

static int tt_wurl_put_port(tt_wurl *u, int64_t port) {
    char text[8];
    if (port < 0) return TT_WU_OK;
    tt_text_put(&u->out, ":", 1);
    tt_text_put(&u->out, text, (size_t)snprintf(text, sizeof text, "%lld", (long long)port));
    return TT_WU_OK;
}

static int64_t tt_wurl_default_port(const tt_wurl *u, const tt_wrules *r) {
    return r->default_port == tt_wurl_known_port(u->out.ptr, u->scheme_end) ? -1 : r->default_port;
}

static int tt_wurl_file_host(tt_wurl *u, const char *p, int64_t n) {
    int err = n == 0 ? TT_WU_OK : tt_wurl_domain_or_ip(p, n, &u->out);
    if (err == TT_WU_OK && tt_wurl_is(u->out.ptr + u->host_start, (int64_t)u->out.len - u->host_start, "localhost"))
        u->out.len = (size_t)u->host_start;
    u->host_end = (int64_t)u->out.len;
    return err;
}

static int tt_wurl_one_host(tt_wurl *u, const tt_wrules *r, const char *p, int64_t n, bool first) {
    int64_t colon = tt_wurl_port_at(p, n), port = -1;
    tt_wslice host = {p, colon};
    if (host.n == 0 && (u->special || colon < n || (first && u->user_end > 0))) return TT_WU_EMPTY_HOST;
    if (host.n == 0 && first) host = r->default_host;
    int err = host.n == 0 ? TT_WU_OK : tt_wurl_host(u, host.p, host.n, &u->out);
    if (first) u->host_end = (int64_t)u->out.len;
    if (err == TT_WU_OK && colon < n) err = tt_wurl_port(u, p + colon + 1, n - colon - 1, &port);
    if (port < 0 && first) port = tt_wurl_default_port(u, r);
    return err == TT_WU_OK ? tt_wurl_put_port(u, port) : err;
}

static int64_t tt_wurl_find(const char *s, int64_t from, int64_t to, char c) {
    while (from < to && s[from] != c) from++;
    return from;
}

static void tt_wurl_userinfo(tt_wurl *u, const char *p, int64_t n) {
    int64_t colon = tt_wurl_find(p, 0, n, ':');
    if (n == 0 || (n == 1 && colon == 0)) return;
    u->user_start = (int64_t)u->out.len;
    tt_wurl_encode(&u->out, p, colon, TT_WS_USERINFO);
    u->user_end = (int64_t)u->out.len;
    if (n - colon > 1) {
        tt_text_put(&u->out, ":", 1);
        u->pass_start = (int64_t)u->out.len;
        tt_wurl_encode(&u->out, p + colon + 1, n - colon - 1, TT_WS_USERINFO);
        u->pass_end = (int64_t)u->out.len;
    }
    tt_text_put(&u->out, "@", 1);
}

static int64_t tt_wurl_last_at(const char *p, int64_t n) {
    while (n > 0 && p[n - 1] != '@') n--;
    return n - 1;
}

static int tt_wurl_authority(tt_wurl *u, const tt_wrules *r, const char *p, int64_t n) {
    int64_t at = u->file ? -1 : tt_wurl_last_at(p, n), from = 0, count = n - at - 1;
    const char *hosts = p + at + 1;
    tt_text_put(&u->out, "//", 2);
    if (at >= 0) tt_wurl_userinfo(u, p, at);
    u->host_start = (int64_t)u->out.len;
    if (u->file) {
        int err = tt_wurl_file_host(u, p, n);
        u->port_end = (int64_t)u->out.len;
        return err;
    }
    for (int64_t i = 0, first = 1; i <= count && r->multi + first > 0; i++) {
        if (i < count && (!r->multi || hosts[i] != ',')) continue;
        int err = tt_wurl_one_host(u, r, hosts + from, i - from, first == 1);
        if (err != TT_WU_OK) return err;
        if (i < count) tt_text_put(&u->out, ",", 1);
        from = i + 1;
        first = 0;
        if (!r->multi) break;
    }
    u->port_end = (int64_t)u->out.len;
    return TT_WU_OK;
}

static int64_t tt_wurl_authority_end(const tt_wurl *u, const char *b, int64_t n) {
    int64_t end = 0;
    while (end < n && !tt_wurl_slash(b[end], u->special)) end++;
    int64_t from = tt_wurl_last_at(b, end) + 1, colon = tt_wurl_port_at(b + from, end - from), i = from + colon + 1;
    if (u->special || from + colon >= end) return end;
    while (i < end && b[i] >= '0' && b[i] <= '9') i++;
    return i < end && b[i] == '\\' ? i : end;
}

static int tt_wurl_body(tt_wurl *u, const tt_wrules *r, const char *b, int64_t n) {
    int64_t at = 0;
    bool authority = true;
    if (u->file) authority = n >= 2 && tt_wurl_slash(b[0], true) && tt_wurl_slash(b[1], true), at = authority ? 2 : 0;
    else if (u->special) while (at < n && tt_wurl_slash(b[at], true)) at++;
    else authority = n >= 2 && b[0] == '/' && b[1] == '/', at = authority ? 2 : 0;
    if (authority) {
        int64_t end = at + tt_wurl_authority_end(u, b + at, n - at);
        int err = tt_wurl_authority(u, r, b + at, end - at);
        if (err != TT_WU_OK) return err;
        at = end;
    } else if (r->default_host.n > 0 && !u->special && n > 0 && b[0] == '/') {
        tt_wurl_authority(u, r, b, 0);
    } else if (u->file) {
        tt_text_put(&u->out, "//", 2);
        u->host_start = u->host_end = u->port_end = (int64_t)u->out.len;
    }
    u->path_start = (int64_t)u->out.len;
    const char *rest = at < n ? b + at : b;
    int64_t rest_n = n - at;
    if (u->special && rest_n == 0) tt_text_put(&u->out, "/", 1);
    else if (u->special || (rest_n > 0 && (rest[0] == '/' || authority))) tt_wurl_path(u, rest, rest_n);
    else tt_wurl_encode(&u->out, rest, rest_n, TT_WS_C0);
    int64_t made = (int64_t)u->out.len - u->path_start;
    u->baseless = !authority && !u->special && r->default_host.n > 0 && (n == 0 || b[0] != '/');
    if (r->default_path.n > 0 && (made == 0 || (made == 1 && u->out.ptr[u->path_start] == '/'))) u->out.len = (size_t)u->path_start;
    if (r->default_path.n > 0 && (int64_t)u->out.len == u->path_start)
        tt_text_put(&u->out, r->default_path.p, (size_t)r->default_path.n);
    u->path_end = (int64_t)u->out.len;
    u->missing_host = u->host_end == u->host_start;
    return TT_WU_OK;
}

static int tt_wurl_core(const char *s, int64_t n, const tt_wrules *r, tt_wurl *u) {
    int64_t at = 0;
    if (n == 0 || !tt_isalpha((unsigned char)s[0])) return TT_WU_RELATIVE;
    while (at < n && (tt_isalnum((unsigned char)s[at]) || (s[at] != 0 && strchr("+-.", s[at]) != NULL))) at++;
    if (at >= n || s[at] != ':') return TT_WU_RELATIVE;
    for (int64_t i = 0; i < at; i++) {
        char c = (char)tt_tolower((unsigned char)s[i]);
        tt_text_put(&u->out, &c, 1);
    }
    u->scheme_end = at;
    tt_text_put(&u->out, ":", 1);
    u->special = tt_wurl_special(u->out.ptr, at);
    u->file = tt_wurl_is(u->out.ptr, at, "file");
    int64_t frag = tt_wurl_find(s, at + 1, n, '#'), query = tt_wurl_find(s, at + 1, frag, '?');
    int err = tt_wurl_body(u, r, s + at + 1, query - at - 1);
    if (err != TT_WU_OK) return err;
    if (query < frag) {
        u->query_start = (int64_t)u->out.len;
        tt_text_put(&u->out, "?", 1);
        tt_wurl_encode(&u->out, s + query + 1, frag - query - 1, u->special ? TT_WS_SPECIAL_QUERY : TT_WS_QUERY);
    }
    if (frag < n) {
        u->frag_start = (int64_t)u->out.len;
        tt_text_put(&u->out, "#", 1);
        for (int64_t i = frag + 1; i < n; i++)
            if (s[i] != 0) tt_wurl_encode(&u->out, s + i, 1, TT_WS_FRAGMENT);
    }
    return TT_WU_OK;
}

static int tt_wurl_parse(const char *raw, int64_t n, const tt_wrules *r, tt_wurl *u) {
    int64_t from = 0, to = n, len = 0;
    *u = (tt_wurl){.query_start = -1, .frag_start = -1};
    if (n == 0) return TT_WU_EMPTY;
    while (from < to && (unsigned char)raw[from] <= 0x20) from++;
    while (to > from && (unsigned char)raw[to - 1] <= 0x20) to--;
    char *buf = tt_alloc((size_t)tt_size(0, n + 1, 1));
    for (int64_t i = from; i < to; i++)
        if (raw[i] != '\t' && raw[i] != '\n' && raw[i] != '\r') buf[len++] = raw[i];
    int err = tt_wurl_core(buf, len, r, u);
    tt_free(buf);
    if (err != TT_WU_OK) tt_free(u->out.ptr);
    return err;
}

static bool tt_wurl_range(const tt_wurl *u, int kind, int64_t *from, int64_t *to) {
    int64_t end = (int64_t)u->out.len, tail = u->frag_start >= 0 ? u->frag_start : end;
    int64_t lo[] = {0, u->user_start, u->pass_start, u->host_start, u->host_end, u->path_start, u->query_start + 1, u->frag_start + 1};
    int64_t hi[] = {u->scheme_end, u->user_end, u->pass_end, u->host_end, u->port_end, u->path_end, tail, end};
    *from = lo[kind];
    *to = hi[kind];
    if (kind == 6) return u->query_start >= 0;
    return kind == 7 ? u->frag_start >= 0 : kind == 0 || *to > *from;
}

static void tt_wurl_unlabel(const char *p, int64_t n, tt_text *out) {
    tt_text decoded = {0};
    bool ok = n > 4 && memcmp(p, "xn--", 4) == 0 && tt_wurl_puny_decode(p + 4, n - 4, &decoded);
    if (ok) tt_text_put(out, decoded.ptr, decoded.len);
    else tt_text_put(out, p, (size_t)n);
    tt_free(decoded.ptr);
}

static void tt_wurl_unicode(const char *p, int64_t n, tt_text *out) {
    int64_t from = 0;
    for (int64_t i = 0; i <= n; i++) {
        if (i < n && p[i] != '.') continue;
        tt_wurl_unlabel(p + from, i - from, out);
        if (i < n) tt_text_put(out, ".", 1);
        from = i + 1;
    }
}

static bool tt_wurl_rendered(const tt_str *href, const tt_str *spec, tt_wurl *u) {
    tt_wrules rules;
    tt_wrules_read(spec, &rules);
    return tt_wurl_parse(href->ptr, href->len, &rules, u) == TT_WU_OK;
}

static tt_str tt_url_part(tt_str *spec, tt_str *href, int kind, int line) {
    (void)line;
    tt_wurl u;
    int64_t from = 0, to = 0;
    if (!tt_wurl_rendered(href, spec, &u)) return tt_no_str();
    tt_text out = {0};
    bool has = tt_wurl_range(&u, kind < 8 ? kind : 3, &from, &to);
    const char *at = u.out.ptr;
    if (kind == 4 && !has) {
        char text[8];
        int64_t known = tt_wurl_known_port(at, u.scheme_end);
        tt_text_put(&out, text, known < 0 ? 0 : (size_t)snprintf(text, sizeof text, "%lld", (long long)known));
    } else if (kind == 4) {
        tt_text_put(&out, at + from + 1, (size_t)(to - from - 1));
    } else if (kind < 8) {
        tt_text_put(&out, at + from, (size_t)(to - from));
    } else {
        if (kind == 9) tt_text_put(&out, at, (size_t)from);
        tt_wurl_unicode(at + from, to - from, &out);
        if (kind == 9) tt_text_put(&out, at + to, u.out.len - (size_t)to);
    }
    tt_free(u.out.ptr);
    return tt_text_str(&out);
}

static bool tt_url_has(tt_str *spec, tt_str *href, int kind, int line) {
    (void)line;
    tt_wurl u;
    int64_t from, to;
    if (!tt_wurl_rendered(href, spec, &u)) return false;
    bool has = tt_wurl_range(&u, kind, &from, &to);
    if (kind == 4 && !has) has = tt_wurl_known_port(u.out.ptr, u.scheme_end) >= 0;
    tt_free(u.out.ptr);
    return has;
}

static bool tt_wurl_scheme_listed(const tt_wrules *r, const tt_wurl *u) {
    for (int64_t i = 0; i < r->count; i++)
        if (r->schemes[i].n == u->scheme_end && memcmp(r->schemes[i].p, u->out.ptr, (size_t)u->scheme_end) == 0) return true;
    return r->count == 0;
}

static void tt_wurl_expected(const tt_wrules *r, tt_text *out) {
    for (int64_t i = 0; i < r->count; i++) {
        const char *sep = i == 0 ? "" : i + 1 == r->count ? " or " : ", ";
        tt_text_put(out, sep, strlen(sep));
        tt_text_put(out, "'", 1);
        tt_text_put(out, r->schemes[i].p, (size_t)r->schemes[i].n);
        tt_text_put(out, "'", 1);
    }
}

static bool tt_wurl_fail(tt_errors *e, const tt_loc *loc, tt_json *input, const char *what) {
    char ctx[160];
    snprintf(ctx, sizeof ctx, "{\"error\":\"%s\"}", what);
    tt_errors_addf(e, "url_parsing", loc, input, ctx, "Input should be a valid URL, %s", what);
    return false;
}

static bool tt_wurl_wrong_scheme(tt_errors *e, const tt_loc *loc, tt_json *input, const tt_wrules *r) {
    tt_text expected = {0}, ctx = {0};
    tt_wurl_expected(r, &expected);
    tt_json_puts(&ctx, "{\"expected_schemes\":");
    tt_json_put_str(&ctx, expected.ptr, (int64_t)expected.len);
    tt_json_puts(&ctx, "}");
    tt_text_put(&ctx, "", 1);
    tt_errors_addf(e, "url_scheme", loc, input, ctx.ptr, "URL scheme should be %.*s", (int)expected.len, expected.ptr);
    tt_free(expected.ptr);
    tt_free(ctx.ptr);
    return false;
}

static bool tt_wurl_too_long(tt_errors *e, const tt_loc *loc, tt_json *input, int64_t max) {
    char ctx[64];
    snprintf(ctx, sizeof ctx, "{\"max_length\":%lld}", (long long)max);
    tt_errors_addf(e, "url_too_long", loc, input, ctx, "URL should have at most %lld character%s", (long long)max, max == 1 ? "" : "s");
    return false;
}

static bool tt_url_read(tt_json *node, const tt_str *spec, tt_str *out, tt_errors *e, const tt_loc *loc) {
    tt_wrules rules;
    tt_wurl u;
    tt_wrules_read(spec, &rules);
    if (node->kind != TT_JSON_STR) {
        tt_errors_addf(e, "url_type", loc, node, NULL, "URL input should be a string or URL");
        return false;
    }
    if (rules.max_length >= 0 && node->len > rules.max_length) return tt_wurl_too_long(e, loc, node, rules.max_length);
    int err = tt_wurl_parse(node->ptr, node->len, &rules, &u);
    if (err != TT_WU_OK) return tt_wurl_fail(e, loc, node, tt_wurl_messages[err]);
    bool listed = tt_wurl_scheme_listed(&rules, &u), missing = u.missing_host && rules.host_required;
    if (listed && u.baseless) {
        tt_free(u.out.ptr);
        return tt_wurl_fail(e, loc, node, tt_wurl_messages[TT_WU_BASELESS]);
    }
    if (listed && !missing) {
        *out = tt_text_str(&u.out);
        tt_v_floor(e, TT_LAX);
        return true;
    }
    tt_free(u.out.ptr);
    if (!listed) return tt_wurl_wrong_scheme(e, loc, node, &rules);
    return tt_wurl_fail(e, loc, node, tt_wurl_messages[TT_WU_EMPTY_HOST]);
}

static tt_str tt_url_new(tt_str *spec, tt_str *input, int line) {
    tt_errors e = {0};
    tt_str out = tt_no_str();
    tt_json node = tt_v_text_node(input);
    bool ok = tt_url_read(&node, spec, &out, &e, NULL);
    if (!ok) tt_model_fail(&e, "function-wrap[wrap_val()]", line);
    tt_errors_drop(&e);
    return ok ? out : tt_no_str();
}
