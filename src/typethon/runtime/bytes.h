typedef tt_str tt_bytes;

#define tt_copy_bytes tt_copy_str
#define tt_eq_bytes tt_eq_str
#define tt_hash_bytes tt_hash_str
#define tt_cmp_bytes tt_cmp_str
#define tt_concat_bytes tt_concat_str
#define tt_extend_bytes tt_extend_str
#define tt_bytes_join tt_str_join
#define tt_bytes_startswith(s, p) tt_str_affixed(s, p, 1, 0, INT64_MAX, false)
#define tt_bytes_endswith(s, p) tt_str_affixed(s, p, 1, 0, INT64_MAX, true)
#define tt_bytes_find(s, sub) tt_str_find_from(s, sub, 0)

enum { TT_UTF8_CODEC, TT_ASCII_CODEC, TT_LATIN1_CODEC };
enum { TT_STRICT_ERRORS, TT_IGNORE_ERRORS, TT_REPLACE_ERRORS };

static tt_bytes tt_bytes_new(const char *p, int64_t n) { return tt_str_known(p, n, n); }

__attribute__((noinline)) static void tt_drop_bytes(tt_bytes *s) {
    if (!tt_str_static(s)) tt_free(s->ptr);
}

static bool tt_bytes_space(unsigned char c) { return c == ' ' || (c >= 9 && c <= 13); }

static bool tt_fits_byte(int64_t b) { return b >= 0 && b < 256; }

static bool tt_bytes_has_byte(tt_bytes *s, int64_t b) {
    return s->len > 0 && memchr(s->ptr, (int)b, (size_t)s->len) != NULL;
}

static tt_bytes tt_repeat_bytes(tt_bytes *s, int64_t n, int line) {
    int64_t k = s->len > 0 && n > 0 ? n : 0;
    if (k && s->len > INT64_MAX / k) {
        tt_raise(TT_OVERFLOW_ERROR, "repeated bytes are too long", line);
        return tt_no_str();
    }
    bool fits = tt_size_fits(0, k, s->len, line);
    if (!fits) return tt_no_str();
    int64_t total = tt_size(0, k, s->len);
    tt_bytes r = tt_str_alloc(total, total);
    for (int64_t c = 0; c < k; c++) {
        memcpy(r.ptr + c * s->len, s->ptr, (size_t)s->len);
    }
    return r;
}

static int64_t tt_bytes_index(tt_bytes *s, int64_t i, int line) {
    if (!tt_check_index(&i, s->len, "index out of range", line)) return 0;
    return (unsigned char)s->ptr[i];
}

static tt_bytes tt_bytes_slice(tt_bytes *s, int64_t a, int64_t b) {
    a = tt_clamp_index(a, s->len);
    b = tt_clamp_index(b, s->len);
    if (b <= a) return tt_bytes_new("", 0);
    return tt_bytes_new(s->ptr + a, b - a);
}

static tt_bytes tt_bytes_step(tt_bytes *s, int64_t a, int64_t b, int64_t step, int64_t given, int line) {
    int64_t k = tt_slice_count(&a, &step, b, given, s->len, line);
    if (k == 0) return tt_bytes_new("", 0);
    tt_bytes r = tt_str_alloc(k, k);
    for (int64_t j = 0; j < k; j++) r.ptr[j] = s->ptr[a + j * step];
    return r;
}

static int64_t tt_bytes_next(tt_bytes *s, int64_t *i) { return (unsigned char)s->ptr[(*i)++]; }

static int64_t tt_bytes_count(tt_bytes *s, tt_bytes *sub) {
    return sub->len == 0 ? tt_size(s->len, 1, 1) : tt_str_count(s, sub);
}

static tt_bytes tt_bytes_between(tt_bytes *s, tt_bytes *repl) {
    int64_t gaps = tt_size(s->len, 1, 1), total = tt_size(s->len, gaps, repl->len);
    tt_bytes out = tt_str_alloc(total, total);
    int64_t at = 0;
    for (int64_t i = 0; i <= s->len; i++) {
        at = tt_put(out.ptr, at, repl->ptr, repl->len);
        if (i < s->len) at = tt_put(out.ptr, at, s->ptr + i, 1);
    }
    return out;
}

static tt_bytes tt_bytes_replace(tt_bytes *s, tt_bytes *old, tt_bytes *repl) {
    return old->len == 0 ? tt_bytes_between(s, repl) : tt_str_replace(s, old, repl);
}

static tt_bytes tt_bytes_case(tt_bytes *s, unsigned char first, int delta) {
    tt_bytes r = tt_str_alloc(s->len, s->len);
    for (int64_t i = 0; i < s->len; i++) {
        unsigned char b = (unsigned char)s->ptr[i];
        r.ptr[i] = (char)(b >= first && b < first + 26 ? b + delta : b);
    }
    return r;
}

static tt_bytes tt_bytes_upper(tt_bytes *s) { return tt_bytes_case(s, 'a', -32); }
static tt_bytes tt_bytes_lower(tt_bytes *s) { return tt_bytes_case(s, 'A', 32); }

static bool tt_bytes_strip_hit(tt_bytes *chars, unsigned char c) {
    if (!chars) return tt_bytes_space(c);
    return tt_bytes_has_byte(chars, c);
}

static tt_bytes tt_bytes_strip(tt_bytes *s, tt_bytes *chars, tt_sides sides) {
    int64_t b = 0, e = s->len;
    while ((sides & TT_LEFT) && b < e && tt_bytes_strip_hit(chars, (unsigned char)s->ptr[b])) b++;
    while ((sides & TT_RIGHT) && e > b && tt_bytes_strip_hit(chars, (unsigned char)s->ptr[e - 1])) e--;
    return tt_bytes_new(s->ptr + b, e - b);
}

static int64_t tt_bytes_skip(tt_bytes *s, int64_t b, bool space) {
    while (b < s->len && tt_bytes_space((unsigned char)s->ptr[b]) == space) b++;
    return b;
}

static int64_t tt_bytes_skip_back(tt_bytes *s, int64_t e, bool space) {
    while (e > 0 && tt_bytes_space((unsigned char)s->ptr[e - 1]) == space) e--;
    return e;
}

typedef struct {
    tt_bytes *data;
    int64_t len, cap;
} tt_bytes_parts;

static void tt_parts_push(tt_bytes_parts *p, const char *at, int64_t n) {
    if (p->len == p->cap) {
        p->cap = tt_grown(p->cap, tt_size(p->len, 1, 1), 4);
        p->data = tt_realloc(p->data, (size_t)tt_size(0, p->cap, sizeof(tt_bytes)));
    }
    p->data[p->len++] = tt_bytes_new(at, n);
}

static bool tt_bytes_sep_ok(tt_bytes *sep, int line) {
    if (!sep || sep->len > 0) return true;
    tt_raise(TT_VALUE_ERROR, "empty separator", line);
    return false;
}

static tt_bytes_parts tt_bytes_split_parts(tt_bytes *s, tt_bytes *sep, int64_t limit, int line) {
    tt_bytes_parts r = {0};
    int64_t i = 0;
    bool usable = tt_bytes_sep_ok(sep, line);
    if (!usable) return r;
    if (limit < 0) limit = INT64_MAX;
    if (!sep) {
        while (limit-- != 0) {
            int64_t b = tt_bytes_skip(s, i, true), e = tt_bytes_skip(s, b, false);
            i = e;
            if (b == e) break;
            tt_parts_push(&r, s->ptr + b, e - b);
        }
        i = tt_bytes_skip(s, i, true);
        if (i < s->len) tt_parts_push(&r, s->ptr + i, s->len - i);
        return r;
    }
    tt_needle nd = tt_needle_of(sep);
    for (int64_t k; limit-- != 0 && (k = tt_needle_find(&nd, s, i)) >= 0; i = k + sep->len)
        tt_parts_push(&r, s->ptr + i, k - i);
    tt_parts_push(&r, s->ptr + i, s->len - i);
    return r;
}

static void tt_parts_reverse(tt_bytes_parts *p) {
    for (int64_t a = 0, b = p->len - 1; a < b; a++, b--) {
        tt_bytes t = p->data[a];
        p->data[a] = p->data[b];
        p->data[b] = t;
    }
}

static tt_bytes_parts tt_bytes_rsplit_parts(tt_bytes *s, tt_bytes *sep, int64_t limit, int line) {
    tt_bytes_parts r = {0};
    int64_t n = s->len, e = n, i = 0;
    if (!tt_bytes_sep_ok(sep, line)) return r;
    if (limit < 0) limit = INT64_MAX;
    if (!sep) {
        while (limit-- != 0 && (e = tt_bytes_skip_back(s, e, true)) > 0) {
            int64_t b = tt_bytes_skip_back(s, e, false);
            tt_parts_push(&r, s->ptr + b, e - b);
            e = b;
        }
        e = tt_bytes_skip_back(s, e, true);
        if (e > 0) tt_parts_push(&r, s->ptr, e);
    } else {
        tt_bytes rs = tt_reversed_bytes(s), rp = tt_reversed_bytes(sep);
        tt_needle nd = tt_needle_of(&rp);
        for (int64_t k; limit-- != 0 && (k = tt_needle_find(&nd, &rs, i)) >= 0; i = k + sep->len)
            tt_parts_push(&r, s->ptr + n - k, k - i);
        tt_parts_push(&r, s->ptr, n - i);
        tt_free(rs.ptr);
        tt_free(rp.ptr);
    }
    tt_parts_reverse(&r);
    return r;
}

static void tt_repr_bytes(tt_bytes *s) {
    bool single = tt_bytes_has_byte(s, '\''), dbl = tt_bytes_has_byte(s, '"');
    char quote = !single || dbl ? '\'' : '"';
    tt_out_char('b');
    tt_out_char(quote);
    for (int64_t i = 0; i < s->len; i++) {
        unsigned char c = (unsigned char)s->ptr[i];
        if (c == '\\' || c == (unsigned char)quote) { tt_out_char('\\'); tt_out_char(c); }
        else if (c == '\t') tt_out_text("\\t");
        else if (c == '\n') tt_out_text("\\n");
        else if (c == '\r') tt_out_text("\\r");
        else if (c < 0x20 || c >= 0x7f) tt_out_format("\\x%02x", (unsigned)c);
        else tt_out_char(c);
    }
    tt_out_char(quote);
}

static void tt_key_error_bytes(tt_bytes *k, int line) {
    if (tt_unwinding) return;
    tt_text text = {0};
    tt_text *was = tt_capture(&text);
    tt_repr_bytes(k);
    tt_capture(was);
    tt_raise_text(TT_KEY_ERROR, &text, text.len, line);
    tt_raised.key = TT_TUPLE_KEY;
}

static tt_str tt_bytes_hex(tt_bytes *s) {
    int64_t n = tt_size(0, s->len, 2);
    tt_str r = tt_str_alloc(n, n);
    for (int64_t i = 0; i < s->len; i++) {
        unsigned char byte = (unsigned char)s->ptr[i];
        r.ptr[2 * i] = "0123456789abcdef"[byte >> 4];
        r.ptr[2 * i + 1] = "0123456789abcdef"[byte & 15];
    }
    return r;
}

static int tt_hex_digit(unsigned char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    return c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
}

static tt_bytes tt_bytes_fromhex(tt_str *s, int line) {
    tt_bytes r = tt_str_alloc(tt_size(0, s->len / 2, 1), 0);
    int64_t n = 0, i = 0;
    while (i < s->len) {
        if (tt_bytes_space((unsigned char)s->ptr[i])) {
            i++;
            continue;
        }
        int hi = tt_hex_digit((unsigned char)s->ptr[i]);
        int lo = i + 1 < s->len ? tt_hex_digit((unsigned char)s->ptr[i + 1]) : -1;
        if (hi < 0 || lo < 0) {
            char msg[96];
            snprintf(msg, sizeof msg, "non-hexadecimal number found in fromhex() arg at position %lld",
                     (long long)tt_count_chars(s->ptr, hi < 0 ? i : i + 1));
            tt_raise(TT_VALUE_ERROR, msg, line);
            tt_free(r.ptr);
            return tt_no_str();
        }
        r.ptr[n++] = (char)(hi * 16 + lo);
        i += 2;
    }
    r.len = r.chars = n;
    return r;
}

static tt_bytes tt_bytes_zeros(int64_t n, int line) {
    if (n < 0) {
        tt_raise(TT_VALUE_ERROR, "negative count", line);
        return tt_no_str();
    }
    tt_bytes r = tt_str_alloc(n, n);
    memset(r.ptr, 0, (size_t)n);
    return r;
}

static tt_bytes tt_bytes_of_ints(const int64_t *v, int64_t n, int line) {
    tt_bytes r = tt_str_alloc(n, n);
    for (int64_t i = 0; i < n; i++) {
        if (tt_fits_byte(v[i])) {
            r.ptr[i] = (char)v[i];
            continue;
        }
        tt_raise(TT_VALUE_ERROR, "bytes must be in range(0, 256)", line);
        tt_free(r.ptr);
        return tt_no_str();
    }
    return r;
}

static const char *tt_codec_name(int64_t codec) {
    return codec == TT_UTF8_CODEC ? "utf-8" : codec == TT_ASCII_CODEC ? "ascii" : "latin-1";
}

static bool tt_utf8_second(unsigned char c, unsigned char d) {
    if (!tt_is_continuation(d)) return false;
    return c == 0xE0 ? d >= 0xA0 : c == 0xED ? d < 0xA0 : c == 0xF0 ? d >= 0x90 : c != 0xF4 || d < 0x90;
}

static bool tt_utf8_step(const unsigned char *s, int64_t n, int64_t i, int64_t *end, const char **why) {
    unsigned char c = s[i];
    int64_t need = c < 0xE0 ? 2 : c < 0xF0 ? 3 : 4, left = n - i;
    *end = i + 1;
    *why = "invalid continuation byte";
    if (c < 0x80) return true;
    if (c < 0xC2 || c > 0xF4) {
        *why = "invalid start byte";
        return false;
    }
    if (left >= 2 && !tt_utf8_second(c, s[i + 1])) return false;
    if (left >= 3 && need >= 3 && !tt_is_continuation(s[i + 2])) {
        *end = i + 2;
        return false;
    }
    if (left >= 4 && need == 4 && !tt_is_continuation(s[i + 3])) {
        *end = i + 3;
        return false;
    }
    if (left < need) {
        *end = n;
        *why = "unexpected end of data";
        return false;
    }
    *end = i + need;
    return true;
}

static bool tt_decode_step(tt_bytes *s, int64_t codec, int64_t i, int64_t *end, const char **why) {
    if (codec == TT_UTF8_CODEC) return tt_utf8_step((const unsigned char *)s->ptr, s->len, i, end, why);
    *end = i + 1;
    *why = "ordinal not in range(128)";
    return codec == TT_LATIN1_CODEC || (unsigned char)s->ptr[i] < 0x80;
}

static void tt_decode_put(tt_text *out, const char *p, int64_t n, int64_t codec) {
    unsigned char c = (unsigned char)p[0];
    if (codec != TT_LATIN1_CODEC || c < 0x80) {
        tt_text_put(out, p, (size_t)n);
        return;
    }
    char two[2] = {(char)(0xC0 | (c >> 6)), (char)(0x80 | (c & 0x3F))};
    tt_text_put(out, two, 2);
}

static void tt_decode_error(tt_bytes *s, int64_t codec, int64_t from, int64_t to, const char *why, int line) {
    char msg[160];
    const char *name = tt_codec_name(codec);
    if (to == from + 1) {
        snprintf(msg, sizeof msg, "'%s' codec can't decode byte 0x%02x in position %lld: %s", name,
                 (unsigned)(unsigned char)s->ptr[from], (long long)from, why);
    } else {
        snprintf(msg, sizeof msg, "'%s' codec can't decode bytes in position %lld-%lld: %s", name, (long long)from,
                 (long long)(to - 1), why);
    }
    tt_raise(TT_UNICODE_DECODE_ERROR, msg, line);
}

static tt_str tt_bytes_decode(tt_bytes *s, int64_t codec, int64_t errors, int line) {
    tt_text out = {0};
    int64_t i = 0, end = 0;
    const char *why = "";
    while (i < s->len) {
        if (tt_decode_step(s, codec, i, &end, &why)) {
            tt_decode_put(&out, s->ptr + i, end - i, codec);
        } else if (errors == TT_STRICT_ERRORS) {
            tt_free(out.ptr);
            tt_decode_error(s, codec, i, end, why, line);
            return tt_no_str();
        } else if (errors == TT_REPLACE_ERRORS) {
            tt_text_put(&out, "\xEF\xBF\xBD", 3);
        }
        i = end;
    }
    return tt_text_str(&out);
}

static int64_t tt_encode_run(tt_str *s, int64_t b, uint32_t limit, int64_t *end) {
    int64_t n = 0, w = 0;
    *end = b;
    while (*end < s->len && tt_char_at(s, *end, &w) >= limit) {
        *end += w;
        n++;
    }
    return n;
}

static void tt_encode_error(tt_str *s, int64_t codec, int64_t at, int64_t index, int64_t count, int line) {
    char msg[200], escaped[16];
    int64_t w = 0;
    uint32_t c = tt_char_at(s, at, &w);
    const char *name = tt_codec_name(codec), *range = codec == TT_ASCII_CODEC ? "128" : "256";
    snprintf(escaped, sizeof escaped, c <= 0xff ? "\\x%02x" : c <= 0xffff ? "\\u%04x" : "\\U%08x", (unsigned)c);
    if (count > 1) {
        snprintf(msg, sizeof msg, "'%s' codec can't encode characters in position %lld-%lld: ordinal not in range(%s)",
                 name, (long long)index, (long long)(index + count - 1), range);
    } else {
        snprintf(msg, sizeof msg, "'%s' codec can't encode character '%s' in position %lld: ordinal not in range(%s)",
                 name, escaped, (long long)index, range);
    }
    tt_raise(TT_UNICODE_ENCODE_ERROR, msg, line);
}

static tt_bytes tt_str_encode(tt_str *s, int64_t codec, int64_t errors, int line) {
    if (codec == TT_UTF8_CODEC) return tt_bytes_new(s->ptr, s->len);
    uint32_t limit = codec == TT_ASCII_CODEC ? 0x80 : 0x100;
    tt_text out = {0};
    int64_t b = 0, w = 0, index = 0, end = 0;
    while (b < s->len) {
        uint32_t c = tt_char_at(s, b, &w);
        if (c < limit) {
            char byte = (char)c;
            tt_text_put(&out, &byte, 1);
            b += w;
            index++;
            continue;
        }
        int64_t count = tt_encode_run(s, b, limit, &end);
        if (errors == TT_STRICT_ERRORS) {
            tt_free(out.ptr);
            tt_encode_error(s, codec, b, index, count, line);
            return tt_no_str();
        }
        for (int64_t k = 0; k < count && errors == TT_REPLACE_ERRORS; k++) tt_text_put(&out, "?", 1);
        b = end;
        index += count;
    }
    tt_bytes r = tt_bytes_new(out.ptr, (int64_t)out.len);
    tt_free(out.ptr);
    return r;
}
