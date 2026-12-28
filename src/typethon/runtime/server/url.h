typedef struct {
    tt_str name, value;
} tt_pair;

typedef struct {
    tt_pair *items;
    int64_t len, cap;
} tt_pairs;

typedef enum { TT_CONV_STR, TT_CONV_PATH, TT_CONV_INT, TT_CONV_FLOAT, TT_CONV_UUID } tt_conv;

typedef struct {
    const char *text;
    int64_t len;
    const char *name;
    int64_t name_len;
    int64_t index;
    tt_conv conv;
    bool param;
} tt_seg;

typedef struct {
    const tt_seg *segs;
    int64_t count, params;
    bool hidden;
} tt_route;

typedef struct {
    int64_t at, len;
} tt_span;

typedef struct {
    const tt_route *route;
    const char *p;
    int64_t n, steps;
    tt_span *spans;
} tt_route_run;

static tt_str tt_text_take(tt_text *t) {
    if (t->len <= 1) {
        tt_str small = tt_text_str(t);
        *t = (tt_text){0};
        return small;
    }
    tt_str s = {t->ptr, (int64_t)t->len, tt_count_chars(t->ptr, (int64_t)t->len)};
    *t = (tt_text){0};
    return s;
}

static void tt_url_bytes(const char *p, int64_t n, bool plus, tt_text *out) {
    int64_t i = 0;
    while (i < n) {
        int64_t start = i;
        while (i < n && p[i] != '%' && !(plus && p[i] == '+')) i++;
        tt_text_put(out, p + start, (size_t)(i - start));
        if (i >= n) break;
        char c = p[i];
        int hi = i + 2 < n ? tt_hex_digit((unsigned char)p[i + 1]) : -1;
        int lo = i + 2 < n ? tt_hex_digit((unsigned char)p[i + 2]) : -1;
        bool escape = c == '%' && hi >= 0 && lo >= 0;
        if (escape) c = (char)(hi * 16 + lo);
        else if (c == '+') c = ' ';
        tt_text_put(out, &c, 1);
        i += escape ? 3 : 1;
    }
}

static tt_str tt_decoded(const char *p, int64_t n, int64_t codec, int64_t errors) {
    tt_bytes read = {.ptr = (char *)(uintptr_t)p, .len = n};
    return tt_bytes_decode(&read, codec, errors, 0);
}

static bool tt_url_plain(const char *p, int64_t n, bool plus) {
    for (int64_t i = 0; i < n; i++) {
        unsigned char c = (unsigned char)p[i];
        if (c >= 0x80 || c == '%' || (plus && c == '+')) return false;
    }
    return true;
}

static tt_str tt_url_decode(const char *p, int64_t n, bool plus) {
    if (tt_url_plain(p, n, plus)) return tt_str_new(p, n);
    tt_text raw = {0};
    tt_url_bytes(p, n, plus, &raw);
    tt_str text = tt_decoded(raw.ptr, (int64_t)raw.len, TT_UTF8_CODEC, TT_REPLACE_ERRORS);
    tt_free(raw.ptr);
    return text;
}

static void tt_url_quote(const char *p, int64_t n, const char *safe, tt_text *out) {
    static const char digits[] = "0123456789ABCDEF";
    for (int64_t i = 0; i < n; i++) {
        unsigned char c = (unsigned char)p[i];
        bool plain = (c >= '0' && c <= '9') || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z');
        plain = plain || c == '_' || c == '.' || c == '-' || c == '~' || (c != 0 && strchr(safe, c) != NULL);
        char coded[3] = {'%', digits[c >> 4], digits[c & 15]};
        if (plain) tt_text_put(out, p + i, 1);
        else tt_text_put(out, coded, 3);
    }
}

static void tt_url_path(const char *p, int64_t n, tt_text *out) {
    for (int64_t i = 0; i < n; i++) {
        const char *coded = p[i] == '?' ? "%3F" : p[i] == '#' ? "%23" : p[i] == '\\' ? "%5C" : NULL;
        tt_text_put(out, coded ? coded : p + i, coded ? 3 : 1);
    }
}

static tt_pair *tt_pairs_add(tt_pairs *ps) {
    if (ps->len == ps->cap) {
        ps->cap = tt_grown(ps->cap, ps->len + 1, 8);
        ps->items = tt_realloc(ps->items, (size_t)tt_size(0, ps->cap, (int64_t)sizeof(tt_pair)));
    }
    return &ps->items[ps->len++];
}

static void tt_pairs_drop(tt_pairs *ps) {
    for (int64_t i = 0; i < ps->len; i++) {
        tt_drop_str(&ps->items[i].name);
        tt_drop_str(&ps->items[i].value);
    }
    tt_free(ps->items);
    *ps = (tt_pairs){0};
}

typedef struct {
    const char *ptr;
    int64_t len, at;
} tt_name_key;

static tt_name_key *tt_names_new(int64_t n) { return tt_alloc((size_t)tt_size(0, n, (int64_t)sizeof(tt_name_key))); }

static int tt_name_order(const void *left, const void *right) {
    const tt_name_key *a = left, *b = right;
    int64_t least = a->len < b->len ? a->len : b->len;
    int order = least > 0 ? memcmp(a->ptr, b->ptr, (size_t)least) : 0;
    if (order != 0) return order;
    if (a->len != b->len) return a->len < b->len ? -1 : 1;
    return a->at < b->at ? -1 : a->at > b->at;
}

static void tt_names_sort(tt_name_key *keys, int64_t n) { qsort(keys, (size_t)n, sizeof(tt_name_key), tt_name_order); }

static int64_t tt_names_end(const tt_name_key *keys, int64_t n, int64_t first) {
    const tt_name_key *a = &keys[first];
    int64_t k = first + 1;
    while (k < n && keys[k].len == a->len && (a->len == 0 || memcmp(keys[k].ptr, a->ptr, (size_t)a->len) == 0)) k++;
    return k;
}

static void tt_pairs_last(tt_pairs *ps) {
    int64_t n = ps->len, kept = 0;
    if (n < 2) return;
    tt_name_key *keys = tt_names_new(n);
    for (int64_t i = 0; i < n; i++) keys[i] = (tt_name_key){ps->items[i].name.ptr, ps->items[i].name.len, i};
    tt_names_sort(keys, n);
    for (int64_t first = 0, end; first < n; first = end) {
        end = tt_names_end(keys, n, first);
        tt_pair *head = &ps->items[keys[first].at], *last = &ps->items[keys[end - 1].at];
        tt_str value = last->value;
        last->value = head->value;
        head->value = value;
        for (int64_t k = first + 1; k < end; k++) {
            tt_pair *old = &ps->items[keys[k].at];
            tt_drop_str(&old->name);
            tt_drop_str(&old->value);
            old->name.len = -1;
        }
    }
    for (int64_t i = 0; i < n; i++)
        if (ps->items[i].name.len >= 0) ps->items[kept++] = ps->items[i];
    ps->len = kept;
    tt_free(keys);
}

static void tt_query_parse(const char *p, int64_t n, tt_pairs *out) {
    int64_t i = 0;
    while (i <= n) {
        int64_t end = i;
        while (end < n && p[end] != '&') end++;
        if (end > i) {
            int64_t eq = i;
            while (eq < end && p[eq] != '=') eq++;
            int64_t at = eq < end ? eq + 1 : end;
            tt_str name = tt_url_decode(p + i, eq - i, true);
            tt_str value = tt_url_decode(p + at, end - at, true);
            *tt_pairs_add(out) = (tt_pair){name, value};
        }
        i = end + 1;
    }
}

static bool tt_cookie_space(unsigned char c) {
    return (c >= 9 && c <= 13) || (c >= 0x1C && c <= 0x20) || c == 0x85 || c == 0xA0;
}

static void tt_cookie_trim(const char *p, int64_t *a, int64_t *b) {
    while (*a < *b && tt_cookie_space((unsigned char)p[*a])) (*a)++;
    while (*b > *a && tt_cookie_space((unsigned char)p[*b - 1])) (*b)--;
}

static void tt_cookie_unquote(const char *p, int64_t n, tt_text *out) {
    if (n < 2 || p[0] != '"' || p[n - 1] != '"') {
        tt_text_put(out, p, (size_t)n);
        return;
    }
    const char *s = p + 1;
    int64_t m = n - 2, i = 0;
    while (i < m) {
        int64_t k = i;
        while (k < m && !(s[k] == '\\' && k + 1 < m && s[k + 1] != '\n')) k++;
        tt_text_put(out, s + i, (size_t)(k - i));
        if (k >= m) break;
        bool octal = k + 3 < m && s[k + 1] >= '0' && s[k + 1] <= '3';
        octal = octal && s[k + 2] >= '0' && s[k + 2] <= '7' && s[k + 3] >= '0' && s[k + 3] <= '7';
        char c = octal ? (char)((s[k + 1] - '0') * 64 + (s[k + 2] - '0') * 8 + (s[k + 3] - '0')) : s[k + 1];
        tt_text_put(out, &c, 1);
        i = k + (octal ? 4 : 2);
    }
}

static tt_str tt_latin1_str(const char *p, int64_t n) {
    return tt_decoded(p, n, TT_LATIN1_CODEC, TT_STRICT_ERRORS);
}

static void tt_cookies_add(const char *p, int64_t n, tt_pairs *out) {
    int64_t i = 0;
    while (i <= n) {
        int64_t end = i;
        while (end < n && p[end] != ';') end++;
        int64_t eq = i;
        while (eq < end && p[eq] != '=') eq++;
        bool pair = eq < end;
        int64_t k0 = i, k1 = pair ? eq : i, v0 = pair ? eq + 1 : i, v1 = end;
        tt_cookie_trim(p, &k0, &k1);
        tt_cookie_trim(p, &v0, &v1);
        if (k1 > k0 || v1 > v0) {
            tt_text raw = {0};
            tt_cookie_unquote(p + v0, v1 - v0, &raw);
            tt_str value = tt_latin1_str(raw.ptr, (int64_t)raw.len);
            tt_free(raw.ptr);
            tt_str key = tt_latin1_str(p + k0, k1 - k0);
            *tt_pairs_add(out) = (tt_pair){key, value};
        }
        i = end + 1;
    }
}

static bool tt_http_token(const char *p, int64_t n) {
    if (n == 0) return false;
    for (int64_t i = 0; i < n; i++) {
        unsigned char c = (unsigned char)p[i];
        bool alnum = (c >= '0' && c <= '9') || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z');
        if (!alnum && (c == 0 || strchr("!#$%&'*+-.^_`|~", c) == NULL)) return false;
    }
    return true;
}

static bool tt_http_text(const char *p, int64_t n) {
    for (int64_t i = 0; i < n; i++) {
        unsigned char c = (unsigned char)p[i];
        if ((c < 0x20 && c != '\t') || c == 0x7F) return false;
    }
    return true;
}

static bool tt_http_ieq(const char *p, int64_t n, const char *lit) {
    if (n != (int64_t)strlen(lit)) return false;
    for (int64_t i = 0; i < n; i++)
        if (tt_tolower((unsigned char)p[i]) != lit[i]) return false;
    return true;
}

static bool tt_http_has_token(const char *v, int64_t n, const char *lit) {
    int64_t i = 0;
    while (i <= n) {
        int64_t e = i, s = i;
        while (e < n && v[e] != ',') e++;
        int64_t t = e;
        while (s < t && (v[s] == ' ' || v[s] == '\t')) s++;
        while (t > s && (v[t - 1] == ' ' || v[t - 1] == '\t')) t--;
        if (tt_http_ieq(v + s, t - s, lit)) return true;
        i = e + 1;
    }
    return false;
}

static int64_t tt_http_digits(const char *v, int64_t n) {
    int64_t size = 0;
    if (n == 0 || n > 18) return -1;
    for (int64_t i = 0; i < n; i++) {
        if (v[i] < '0' || v[i] > '9') return -1;
        size = size * 10 + (v[i] - '0');
    }
    return size;
}

static bool tt_http_field(const char *b, int64_t a, int64_t eol, int64_t *colon, int64_t *v0, int64_t *v1) {
    int64_t c = a, s, e = eol;
    while (c < eol && b[c] != ':') c++;
    if (c >= eol || !tt_http_token(b + a, c - a)) return false;
    s = c + 1;
    while (s < e && (b[s] == ' ' || b[s] == '\t')) s++;
    while (e > s && (b[e - 1] == ' ' || b[e - 1] == '\t')) e--;
    if (!tt_http_text(b + s, e - s)) return false;
    *colon = c;
    *v0 = s;
    *v1 = e;
    return true;
}

static bool tt_route_word(char c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_';
}

static bool tt_route_ident(const char *p, int64_t *at) {
    int64_t k = *at;
    if (p[k] >= '0' && p[k] <= '9') return false;
    while (tt_route_word(p[k])) k++;
    if (k == *at) return false;
    *at = k;
    return true;
}

static int tt_route_conv(const char *p, int64_t n) {
    static const char *const names[] = {"str", "path", "int", "float", "uuid"};
    for (int i = 0; i < 5; i++)
        if ((int64_t)strlen(names[i]) == n && memcmp(p, names[i], (size_t)n) == 0) return i;
    return -1;
}

static int64_t tt_route_param(const char *pattern, int64_t i, tt_seg *seg) {
    if (pattern[i] != '{') return 0;
    int64_t j = i + 1;
    if (!tt_route_ident(pattern, &j)) return 0;
    *seg = (tt_seg){.name = pattern + i + 1, .name_len = j - i - 1, .conv = TT_CONV_STR, .param = true};
    if (pattern[j] == ':') {
        int64_t from = j + 1, to = from;
        if (!tt_route_ident(pattern, &to)) return 0;
        int conv = tt_route_conv(pattern + from, to - from);
        if (pattern[to] != '}') return 0;
        if (conv < 0) return -1;
        seg->conv = (tt_conv)conv;
        return to + 1;
    }
    return pattern[j] == '}' ? j + 1 : 0;
}

static bool tt_route_repeats(const tt_seg *segs, int64_t count, const tt_seg *seg) {
    for (int64_t i = 0; i < count; i++) {
        bool same = segs[i].param && segs[i].name_len == seg->name_len;
        if (same && memcmp(segs[i].name, seg->name, (size_t)seg->name_len) == 0) return true;
    }
    return false;
}

static bool tt_route_compile(const char *pattern, tt_route *out) {
    int64_t n = (int64_t)strlen(pattern), count = 0, params = 0, i = 0;
    tt_seg *segs = tt_alloc((size_t)tt_size(0, n + 1, (int64_t)sizeof(tt_seg)));
    while (i < n) {
        tt_seg seg = {0};
        int64_t used = tt_route_param(pattern, i, &seg);
        if (used < 0 || (used > 0 && tt_route_repeats(segs, count, &seg))) {
            tt_free(segs);
            return false;
        }
        if (used > 0) {
            seg.index = params++;
            i = used;
        } else {
            int64_t start = i++;
            while (i < n && tt_route_param(pattern, i, &seg) == 0) i++;
            seg = (tt_seg){.text = pattern + start, .len = i - start};
        }
        segs[count++] = seg;
    }
    *out = (tt_route){.segs = segs, .count = count, .params = params};
    return true;
}

static void tt_route_drop(tt_route *route) {
    tt_free((void *)route->segs);
    *route = (tt_route){0};
}

static int64_t tt_route_digits(const char *p, int64_t n, int64_t at) {
    int64_t k = at;
    while (k < n && p[k] >= '0' && p[k] <= '9') k++;
    return k;
}

static int64_t tt_route_uuid(const char *p, int64_t room) {
    int64_t at = 0;
    for (int k = 0; k < 32; k++) {
        bool group = k == 8 || k == 12 || k == 16 || k == 20;
        if (group && at < room && p[at] == '-') at++;
        if (at >= room || tt_hex_digit((unsigned char)p[at]) < 0) return 0;
        at++;
    }
    return at;
}

static int64_t tt_route_longest(tt_conv conv, const char *p, int64_t room) {
    int64_t len = 0;
    if (conv == TT_CONV_UUID) return tt_route_uuid(p, room);
    if (conv == TT_CONV_INT || conv == TT_CONV_FLOAT) {
        len = tt_route_digits(p, room, 0);
        if (conv == TT_CONV_INT || len == 0 || len == room || p[len] != '.') return len;
        int64_t end = tt_route_digits(p, room, len + 1);
        return end > len + 1 ? end : len;
    }
    char stop = conv == TT_CONV_STR ? '/' : '\n';
    while (len < room && p[len] != stop) len++;
    return len;
}

static int64_t tt_route_shorter(tt_conv conv, const char *p, int64_t len) {
    if (conv == TT_CONV_UUID) return 0;
    return len - (conv == TT_CONV_FLOAT && len > 1 && p[len - 2] == '.' ? 2 : 1);
}

static bool tt_route_from(tt_route_run *run, int64_t at, int64_t pos) {
    const tt_route *route = run->route;
    if (at == route->count) return pos == run->n;
    const tt_seg *seg = &route->segs[at];
    if (!seg->param) {
        if (run->n - pos < seg->len || memcmp(run->p + pos, seg->text, (size_t)seg->len) != 0) return false;
        return tt_route_from(run, at + 1, pos + seg->len);
    }
    const char *p = run->p + pos;
    int64_t least = seg->conv != TT_CONV_PATH, len = tt_route_longest(seg->conv, p, run->n - pos);
    for (; len >= least; len = tt_route_shorter(seg->conv, p, len)) {
        if (--run->steps < 0) return false;
        if (run->spans) run->spans[seg->index] = (tt_span){pos, len};
        if (tt_route_from(run, at + 1, pos + len)) return true;
    }
    return false;
}

static bool tt_route_match(const tt_route *route, const char *p, int64_t n, tt_span *spans) {
    tt_route_run run = {route, p, n, 100000, spans};
    return tt_route_from(&run, 0, 0);
}

static bool tt_url_redirect_slashes(const tt_route *routes, int64_t count, const char *p, int64_t n, tt_text *to) {
    if (n == 1 && p[0] == '/') return false;
    int64_t end = n;
    if (n > 0 && p[n - 1] == '/') {
        while (end > 0 && p[end - 1] == '/') end--;
        tt_text_put(to, p, (size_t)end);
    } else {
        tt_text_put(to, p, (size_t)n);
        tt_text_put(to, "/", 1);
    }
    for (int64_t i = 0; i < count; i++)
        if (!routes[i].hidden && tt_route_match(&routes[i], to->ptr, (int64_t)to->len, NULL)) return true;
    return false;
}
