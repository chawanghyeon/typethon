static tt_str tt_repeat_str(tt_str *s, int64_t n, int line) {
    int64_t k = n > 0 && s->len ? n : 0;
    if (k && s->chars > INT64_MAX / k) {
        tt_raise(TT_OVERFLOW_ERROR, "repeated string is too long", line);
        return tt_no_str();
    }
    if (!tt_size_fits(0, k, s->len, line)) return tt_no_str();
    tt_str r = tt_str_try(tt_size(0, k, s->len), k * s->chars, line);
    if (!r.len) return r;
    for (int64_t c = 0; c < k; c++) memcpy(r.ptr + c * s->len, s->ptr, (size_t)s->len);
    return r;
}

static tt_str tt_str_join(tt_str *sep, tt_str *parts, int64_t n) {
    int64_t total = n > 0 ? tt_size(0, n - 1, sep->len) : 0, chars = n > 0 ? (n - 1) * sep->chars : 0;
    for (int64_t k = 0; k < n; k++) {
        total = tt_size(total, 1, parts[k].len);
        chars += parts[k].chars;
    }
    tt_str r = tt_str_try(total, chars, 0);
    int64_t at = 0;
    for (int64_t k = 0; r.len && k < n; k++) {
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

static bool tt_white_space(uint32_t c) {
    if (c < 0x80) return c == ' ' || (c >= '\t' && c <= '\r');
    if (c >= 0x2000 && c <= 0x200A) return true;
    return c == 0x85 || c == 0xA0 || c == 0x1680 || c == 0x2028 || c == 0x2029 || c == 0x202F || c == 0x205F || c == 0x3000;
}

static int64_t tt_trim_white(const char **s, int64_t n) {
    tt_str held = tt_str_view(*s, n);
    int64_t b = 0, w;
    while (b < n && tt_white_space(tt_char_at(&held, b, &w))) b += w;
    while (n > b) {
        int64_t k = tt_char_before(&held, n, b);
        if (!tt_white_space(tt_utf8_decode(held.ptr + k, n - k))) break;
        n = k;
    }
    *s += b;
    return n - b;
}

static tt_str tt_trimmed(tt_str *s, int line) {
    (void)line;
    const char *kept = s->ptr;
    int64_t n = tt_trim_white(&kept, s->len);
    return tt_str_new(kept, n);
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
        if (s->len != s->chars && tt_is_continuation(c)) continue;
        n++;
        col = c == '\n' || c == '\r' ? 0 : col + 1;
    }
    *chars = n;
    return at;
}

static tt_str tt_str_expandtabs(tt_str *s, int tabsize, int line) {
    int64_t chars, size = tt_str_tabs(s, tabsize, NULL, &chars);
    tt_str r = tt_str_try(size, chars, line);
    if (r.len) tt_str_tabs(s, tabsize, r.ptr, &chars);
    return r;
}

static bool tt_translate_pick(tt_str *from, tt_str *to, uint32_t c, int64_t *at, int64_t *size) {
    bool found = false;
    int64_t fw, tb = 0;
    for (int64_t fb = 0; fb < from->len; fb += fw) {
        uint32_t f = tt_char_at(from, fb, &fw);
        int64_t tw = tt_char_width(to, tb);
        if (f == c) {
            *at = tb;
            *size = tw;
            found = true;
        }
        tb += tw;
    }
    return found;
}

static tt_str tt_str_translate(tt_str *s, tt_str *from, tt_str *to, tt_str *drop, int line) {
    if (from->chars != to->chars) {
        tt_raise(TT_VALUE_ERROR, "the first two maketrans arguments must have equal length", line);
        return tt_no_str();
    }
    tt_text out = {0};
    for (int64_t b = 0, w; b < s->len; b += w) {
        uint32_t c = tt_char_at(s, b, &w);
        int64_t at, size;
        if (drop && tt_strip_hit(drop, c)) continue;
        if (tt_translate_pick(from, to, c, &at, &size)) tt_text_put(&out, to->ptr + at, (size_t)size);
        else tt_text_put(&out, s->ptr + b, (size_t)w);
    }
    return tt_text_str(&out);
}

static tt_str tt_str_ascii(tt_str *s, int line) {
    tt_text out = {0};
    for (int64_t at = 0, w; at < s->len; at += w) {
        uint32_t c = tt_char_at(s, at, &w);
        char buf[16];
        if (c < 0x80) tt_text_put(&out, s->ptr + at, (size_t)w);
        else {
            int n = c < 0x100 ? snprintf(buf, sizeof buf, "\\x%02x", c)
                  : c < 0x10000 ? snprintf(buf, sizeof buf, "\\u%04x", c)
                                : snprintf(buf, sizeof buf, "\\U%08x", c);
            tt_text_put(&out, buf, (size_t)n);
        }
    }
    return tt_text_str(&out);
}

static void tt_trim(const char **start, const char **end) {
    while (*start < *end && tt_isspace((unsigned char)**start)) ++*start;
    while (*end > *start && tt_isspace((unsigned char)(*end)[-1])) --*end;
}

static int tt_hex_digit(unsigned char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    return c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
}
