static tt_str tt_repeat_str(tt_str *s, int64_t n, int line) {
    int64_t k = n > 0 && s->len ? n : 0;
    if (k && s->chars > INT64_MAX / k) {
        tt_raise(TT_OVERFLOW_ERROR, "repeated string is too long", line);
        return tt_no_str();
    }
    if (!tt_size_fits(0, k, s->len, line)) return tt_no_str();
    tt_str r = tt_str_alloc(tt_size(0, k, s->len), k * s->chars);
    for (int64_t c = 0; c < k; c++) memcpy(r.ptr + c * s->len, s->ptr, (size_t)s->len);
    return r;
}

static tt_str tt_str_join(tt_str *sep, tt_str *parts, int64_t n) {
    int64_t total = n > 0 ? tt_size(0, n - 1, sep->len) : 0, chars = n > 0 ? (n - 1) * sep->chars : 0;
    for (int64_t k = 0; k < n; k++) {
        total = tt_size(total, 1, parts[k].len);
        chars += parts[k].chars;
    }
    tt_str r = tt_str_alloc(total, chars);
    int64_t at = 0;
    for (int64_t k = 0; k < n; k++) {
        if (k) at = tt_put(r.ptr, at, sep->ptr, sep->len);
        at = tt_put(r.ptr, at, parts[k].ptr, parts[k].len);
    }
    return r;
}

static bool tt_strip_hit(tt_str *chars, uint32_t c) {
    if (!chars) return tt_is_space(c);
    int64_t w;
    for (int64_t k = 0; k < chars->len; k += w)
        if (tt_char_at(chars, k, &w) == c) return true;
    return false;
}

typedef enum { TT_LEFT = 1, TT_RIGHT = 2, TT_BOTH = TT_LEFT | TT_RIGHT } tt_sides;

static int64_t tt_strip_end(tt_str *s, tt_str *chars, int64_t b, int64_t e) {
    while (e > b) {
        int64_t k = tt_char_before(s, e, b);
        if (!tt_strip_hit(chars, tt_utf8_decode(s->ptr + k, e - k))) break;
        e = k;
    }
    return e;
}

static tt_str tt_str_strip(tt_str *s, tt_str *chars, tt_sides sides) {
    int64_t b = 0, e = s->len, w;
    while ((sides & TT_LEFT) && b < e && tt_strip_hit(chars, tt_char_at(s, b, &w))) b += w;
    if (sides & TT_RIGHT) e = tt_strip_end(s, chars, b, e);
    return tt_str_new(s->ptr + b, e - b);
}

static bool tt_str_isascii(tt_str *s) { return s->len == s->chars; }

static int64_t tt_str_tabs(tt_str *s, int64_t tabsize, char *out, int64_t *chars) {
    int64_t at = 0, col = 0, n = 0;
    for (int64_t b = 0; b < s->len; b++) {
        unsigned char c = (unsigned char)s->ptr[b];
        if (c == '\t') {
            int64_t pad = tabsize > 0 ? tabsize - col % tabsize : 0;
            if (out) memset(out + at, ' ', (size_t)pad);
            at = tt_size(at, 1, pad);
            col += pad;
            n += pad;
            continue;
        }
        if (out) out[at] = (char)c;
        at++;
        if (tt_is_continuation(c)) continue;
        n++;
        col = c == '\n' || c == '\r' ? 0 : col + 1;
    }
    *chars = n;
    return at;
}

static tt_str tt_str_expandtabs(tt_str *s, int64_t tabsize) {
    int64_t chars, size = tt_str_tabs(s, tabsize, NULL, &chars);
    tt_str r = tt_str_alloc(size, chars);
    tt_str_tabs(s, tabsize, r.ptr, &chars);
    return r;
}

static void tt_trim(const char **start, const char **end) {
    while (*start < *end && isspace((unsigned char)**start)) ++*start;
    while (*end > *start && isspace((unsigned char)(*end)[-1])) --*end;
}

static int tt_hex_digit(unsigned char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    return c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
}
