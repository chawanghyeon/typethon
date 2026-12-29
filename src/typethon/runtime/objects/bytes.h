typedef tt_str tt_bytes;

#define tt_copy_bytes tt_copy_str
#define tt_eq_bytes tt_eq_str
#define tt_hash_bytes tt_hash_str
#define tt_cmp_bytes tt_cmp_str
#define tt_concat_bytes tt_concat_str
#define tt_extend_bytes tt_extend_str
#define tt_bytes_join tt_str_join
#define tt_bytes_zfill(s, width, line) tt_zero_fill(s, (s)->len, width, line)

enum {
    TT_UTF8_CODEC,
    TT_ASCII_CODEC,
    TT_LATIN1_CODEC,
    TT_UTF8_SIG_CODEC,
    TT_UTF16_CODEC,
    TT_UTF16_LE_CODEC,
    TT_UTF16_BE_CODEC,
    TT_CP1252_CODEC
};
enum { TT_STRICT_ERRORS, TT_IGNORE_ERRORS, TT_REPLACE_ERRORS, TT_XML_ERRORS, TT_BACKSLASH_ERRORS };

static tt_bytes tt_bytes_new(const char *p, int64_t n) { return tt_str_known(p, n, n); }
static unsigned char tt_byte_at(const tt_bytes *s, int64_t i) { return (unsigned char)s->ptr[i]; }

static bool tt_bytes_space(unsigned char c) { return c == ' ' || (c >= 9 && c <= 13); }

static bool tt_fits_byte(int64_t b) { return b >= 0 && b < 256; }

static int64_t tt_ord_bytes(tt_bytes *s, int line) { return s->len == 1 ? tt_byte_at(s, 0) : tt_ord_of(s->len, line); }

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
    tt_bytes r = tt_str_try(total, total, line);
    for (int64_t c = 0; r.len && c < k; c++) {
        memcpy(r.ptr + c * s->len, s->ptr, (size_t)s->len);
    }
    return r;
}

static tt_bytes tt_random_bytes(int64_t n, int line) {
    if (n < 0) {
        tt_raise(TT_VALUE_ERROR, "negative argument not allowed", line);
        return tt_no_str();
    }
    tt_bytes made = tt_str_try(n, n, line);
    if (made.len == 0 || tt_entropy(made.ptr, (size_t)n)) return made;
    tt_drop_bytes(&made);
    tt_raise(TT_O_S_ERROR, "no source of random bytes for the program", line);
    return tt_no_str();
}

static int64_t tt_bytes_index(tt_bytes *s, int64_t i, int line) {
    if (!tt_check_index(&i, s->len, "index out of range", line)) return 0;
    return tt_byte_at(s, i);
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

static tt_bytes tt_bytes_between(tt_bytes *s, tt_bytes *repl, int line) {
    int64_t gaps = tt_size(s->len, 1, 1);
    if (!tt_size_fits(s->len, gaps, repl->len, line)) return tt_no_str();
    int64_t total = tt_size(s->len, gaps, repl->len), at = 0;
    tt_bytes out = tt_str_try(total, total, line);
    for (int64_t i = 0; out.len && i <= s->len; i++) {
        at = tt_put(out.ptr, at, repl->ptr, repl->len);
        if (i < s->len) at = tt_put(out.ptr, at, s->ptr + i, 1);
    }
    return out;
}

static tt_bytes tt_bytes_replace(tt_bytes *s, tt_bytes *old, tt_bytes *repl, int line) {
    return old->len == 0 ? tt_bytes_between(s, repl, line) : tt_str_replace_first(s, old, repl, -1, line);
}

static tt_bytes tt_bytes_case(tt_bytes *s, unsigned char first, int delta) {
    tt_bytes r = tt_str_alloc(s->len, s->len);
    for (int64_t i = 0; i < s->len; i++) {
        unsigned char b = tt_byte_at(s, i);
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

static tt_bytes_parts tt_bytes_lines_parts(tt_bytes *s, bool keep) {
    tt_bytes_parts r = {0};
    int64_t start = 0, b = 0;
    while (b < s->len) {
        char c = s->ptr[b++];
        if (c != '\n' && c != '\r') continue;
        int64_t end = b - 1;
        bool pair = c == '\r' && b < s->len && s->ptr[b] == '\n';
        b += pair;
        tt_parts_push(&r, s->ptr + start, (keep ? b : end) - start);
        start = b;
    }
    if (start < s->len) tt_parts_push(&r, s->ptr + start, s->len - start);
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
        unsigned char c = tt_byte_at(s, i);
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
    tt_raise_shown_key(&text, was, line);
}

static tt_str tt_bytes_hex_grouped(tt_bytes *s, char sep, int64_t per) {
    int64_t size = per < 0 ? -per : per, seps = size && s->len ? (s->len - 1) / size : 0;
    int64_t lead = per < 0 ? size : s->len - seps * size, at = 0;
    int64_t n = tt_size(seps, s->len, 2);
    tt_str r = tt_str_alloc(n, n);
    for (int64_t i = 0; i < s->len; i++) {
        unsigned char byte = tt_byte_at(s, i);
        if (i >= lead && (i - lead) % size == 0) r.ptr[at++] = sep;
        r.ptr[at++] = "0123456789abcdef"[byte >> 4];
        r.ptr[at++] = "0123456789abcdef"[byte & 15];
    }
    return r;
}

static tt_str tt_bytes_hex(tt_bytes *s) { return tt_bytes_hex_grouped(s, ' ', 0); }

static tt_str tt_bytes_hex_apart(tt_bytes *s, tt_str *sep, int64_t count, int64_t per, int line) {
    if (per < INT32_MIN || per > INT32_MAX) tt_raise(TT_OVERFLOW_ERROR, TT_NOT_C_INT, line);
    else if (count != 1) tt_raise(TT_VALUE_ERROR, "sep must be length 1.", line);
    else if ((unsigned char)sep->ptr[0] >= 0x80) tt_raise(TT_VALUE_ERROR, "sep must be ASCII.", line);
    else return tt_bytes_hex_grouped(s, sep->ptr[0], per);
    return tt_no_str();
}

static tt_str tt_bytes_hex_by_str(tt_bytes *s, tt_str *sep, int64_t per, int line) {
    return tt_bytes_hex_apart(s, sep, tt_str_len(sep), per, line);
}

static tt_str tt_bytes_hex_by_bytes(tt_bytes *s, tt_bytes *sep, int64_t per, int line) {
    return tt_bytes_hex_apart(s, sep, sep->len, per, line);
}

static tt_bytes tt_bytes_not_hex(tt_str *s, int64_t at, int line) {
    char msg[96] = "fromhex() arg must contain an even number of hexadecimal digits";
    if (at < s->len || TT_PYTHON < 314)
        snprintf(msg, sizeof msg, "non-hexadecimal number found in fromhex() arg at position %lld",
                 (long long)tt_count_chars(s->ptr, at));
    tt_raise(TT_VALUE_ERROR, msg, line);
    return tt_no_str();
}

static tt_bytes tt_bytes_fromhex(tt_str *s, int line) {
    tt_bytes r = tt_str_alloc(tt_size(0, s->len / 2, 1), 0);
    int64_t n = 0, i = 0;
    while (i < s->len && s->chars < s->len && (unsigned char)s->ptr[i] < 0x80) i++;
    while (i < s->len) {
        if (tt_bytes_space((unsigned char)s->ptr[i])) {
            i++;
            continue;
        }
        int hi = tt_hex_digit((unsigned char)s->ptr[i]);
        int lo = i + 1 < s->len ? tt_hex_digit((unsigned char)s->ptr[i + 1]) : -1;
        if (hi < 0 || lo < 0) {
            tt_free(r.ptr);
            return tt_bytes_not_hex(s, hi < 0 ? i : i + 1, line);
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
    tt_bytes r = tt_str_try(n, n, line);
    memset(r.ptr, 0, (size_t)r.len);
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

static bool tt_byte_ok(int64_t v, int line) {
    if (!tt_fits_byte(v)) tt_raise(TT_VALUE_ERROR, "byte must be in range(0, 256)", line);
    return tt_fits_byte(v);
}

static tt_bytes tt_one_byte(int64_t v, int line) {
    if (!tt_byte_ok(v, line)) return tt_no_str();
    tt_bytes r = tt_str_alloc(1, 1);
    r.ptr[0] = (char)v;
    return r;
}

static const char *tt_codec_name(int64_t codec) {
    static const char *const names[] = {"utf-8", "ascii", "latin-1", "utf-8", "utf-16", "utf-16-le", "utf-16-be", "charmap"};
    return names[codec];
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
    if (tt_unwinding) return;
    if (to == from + 1) {
        snprintf(msg, sizeof msg, "'%s' codec can't decode byte 0x%02x in position %lld: %s", name,
                 (unsigned)(unsigned char)s->ptr[from], (long long)from, why);
    } else {
        snprintf(msg, sizeof msg, "'%s' codec can't decode bytes in position %lld-%lld: %s", name, (long long)from,
                 (long long)(to - 1), why);
    }
    tt_raise(TT_UNICODE_DECODE_ERROR, msg, line);
    TT_GIVE("(sy#nns)", name, s->ptr, s->len, from, to, why);
}

typedef struct {
    int64_t start, end;
    tt_str reason, encoding;
} tt_codec_error;

static bool tt_codec_error_of(const tt_exception *e, tt_codec_error *found) {
    char said[256];
    int64_t n = e->text.len < 255 ? e->text.len : 255;
    memcpy(said, e->text.ptr, (size_t)n);
    said[n] = 0;
    char *named = strstr(said, "' codec can't "), *place = strstr(said, " in position "), *rest = said;
    if (said[0] != '\'' || !named || !place) return false;
    found->start = strtoll(place + 13, &rest, 10);
    found->end = (*rest == '-' ? strtoll(rest + 1, &rest, 10) : found->start) + 1;
    if (*rest != ':') return false;
    int64_t from = rest - said + 2;
    found->reason = tt_str_view(e->text.ptr + from, e->text.len - from);
    found->encoding = tt_str_view(e->text.ptr + 1, named - said - 1);
    return true;
}

static void tt_decode_shown(tt_text *out, tt_bytes *s, int64_t from, int64_t to, int64_t errors) {
    if (errors == TT_REPLACE_ERRORS) tt_text_put(out, "\xEF\xBF\xBD", 3);
    for (int64_t i = from; i < to && errors == TT_BACKSLASH_ERRORS; i++) {
        char shown[8];
        snprintf(shown, sizeof shown, "\\x%02x", (unsigned)tt_byte_at(s, i));
        tt_text_put(out, shown, 4);
    }
}

static bool tt_decode_into(tt_text *out, tt_bytes *s, int64_t codec, int64_t errors, int line) {
    int64_t i = 0, end = 0;
    const char *why = "";
    while (i < s->len) {
        if (tt_decode_step(s, codec, i, &end, &why)) {
            tt_decode_put(out, s->ptr + i, end - i, codec);
        } else if (errors == TT_STRICT_ERRORS) {
            tt_decode_error(s, codec, i, end, why, line);
            return false;
        } else {
            tt_decode_shown(out, s, i, end, errors);
        }
        i = end;
    }
    return true;
}

static tt_str tt_bytes_decode(tt_bytes *s, int64_t codec, int64_t errors, int line) {
    tt_text out = {0};
    if (tt_decode_into(&out, s, codec, errors, line)) return tt_text_str(&out);
    tt_free(out.ptr);
    return tt_no_str();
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
    if (tt_unwinding) return;
    char msg[200], escaped[16];
    int64_t w = 0;
    uint32_t c = tt_char_at(s, at, &w);
    const char *name = tt_codec_name(codec), *why = "ordinal not in range(256)";
    if (codec == TT_ASCII_CODEC) why = "ordinal not in range(128)";
    if (codec == TT_CP1252_CODEC) why = "character maps to <undefined>";
    snprintf(escaped, sizeof escaped, c <= 0xff ? "\\x%02x" : c <= 0xffff ? "\\u%04x" : "\\U%08x", (unsigned)c);
    if (count > 1) {
        snprintf(msg, sizeof msg, "'%s' codec can't encode characters in position %lld-%lld: %s", name,
                 (long long)index, (long long)(index + count - 1), why);
    } else {
        snprintf(msg, sizeof msg, "'%s' codec can't encode character '%s' in position %lld: %s", name, escaped,
                 (long long)index, why);
    }
    tt_raise(TT_UNICODE_ENCODE_ERROR, msg, line);
    TT_GIVE("(ss#nns)", name, s->ptr, s->len, index, index + count, why);
}

static void tt_encode_put(tt_text *out, tt_str *s, int64_t from, int64_t to, int64_t errors) {
    for (int64_t b = from, w = 0; b < to && errors != TT_IGNORE_ERRORS; b += w) {
        char shown[16] = "?";
        uint32_t c = tt_char_at(s, b, &w);
        if (errors == TT_XML_ERRORS) snprintf(shown, sizeof shown, "&#%u;", (unsigned)c);
        if (errors == TT_BACKSLASH_ERRORS) {
            const char *form = c < 0x100 ? "\\x%02x" : c < 0x10000 ? "\\u%04x" : "\\U%08x";
            snprintf(shown, sizeof shown, form, (unsigned)c);
        }
        tt_text_put(out, shown, strlen(shown));
    }
}

static tt_bytes tt_text_bytes(tt_text *text) {
    tt_bytes r = tt_bytes_new(text->ptr, (int64_t)text->len);
    tt_free(text->ptr);
    return r;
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
        tt_encode_put(&out, s, b, end, errors);
        b = end;
        index += count;
    }
    return tt_text_bytes(&out);
}

static int64_t tt_bytes_found(int64_t k, int line) {
    if (k < 0) tt_raise(TT_VALUE_ERROR, "subsection not found", line);
    return k;
}

static tt_bytes tt_bytes_justify(tt_bytes *s, int64_t width, tt_bytes *fill, char how, int line) {
    if (fill->len == 1) return tt_str_justify(s, width, fill, how, line);
    const char *name = how == '<' ? "ljust" : how == '>' ? "rjust" : "center";
    char why[80];
    snprintf(why, sizeof why, "%s() argument 2 must be a byte string of length 1, not bytes", name);
    tt_raise(TT_TYPE_ERROR, why, line);
    return tt_no_str();
}

static tt_bytes tt_bytes_title(tt_bytes *s, int line) {
    tt_bytes r = tt_bytes_lower(s);
    bool inside = false;
    for (int64_t i = 0; i < r.len; i++) {
        bool letter = tt_isalpha((unsigned char)r.ptr[i]);
        if (letter && !inside) r.ptr[i] = (char)(r.ptr[i] ^ 32);
        inside = letter;
    }
    return r;
}

static tt_bytes tt_bytes_capitalize(tt_bytes *s, int line) {
    tt_bytes r = tt_bytes_lower(s);
    if (r.len > 0 && tt_isalpha((unsigned char)r.ptr[0])) r.ptr[0] = (char)(r.ptr[0] ^ 32);
    return r;
}

static tt_bytes tt_bytes_swapcase(tt_bytes *s, int line) {
    tt_bytes r = tt_bytes_lower(s);
    for (int64_t i = 0; i < r.len; i++) {
        if (tt_isalpha((unsigned char)r.ptr[i]) && r.ptr[i] == s->ptr[i]) r.ptr[i] = (char)(r.ptr[i] ^ 32);
    }
    return r;
}

static bool tt_bytes_is_title(tt_bytes *s, int line) {
    bool cased = false, inside = false;
    for (int64_t i = 0; i < s->len; i++) {
        int c = (unsigned char)s->ptr[i];
        bool letter = tt_isalpha(c), upper = tt_isupper(c);
        if (letter && upper == inside) return false;
        inside = letter;
        cased = cased || letter;
    }
    return cased;
}

static tt_bytes tt_bytes_mapped(tt_bytes *s, const char *table, tt_bytes *drop) {
    int64_t kept = 0, at = 0;
    for (int64_t i = 0; i < s->len; i++) kept += !tt_bytes_has_byte(drop, (unsigned char)s->ptr[i]);
    tt_bytes r = tt_str_alloc(kept, kept);
    for (int64_t i = 0; i < s->len; i++) {
        unsigned char c = tt_byte_at(s, i);
        if (!tt_bytes_has_byte(drop, c)) r.ptr[at++] = table ? table[c] : (char)c;
    }
    return r;
}

static tt_bytes tt_bytes_without(tt_bytes *s, tt_bytes *drop, int line) { return tt_bytes_mapped(s, NULL, drop); }

static tt_bytes tt_bytes_translate(tt_bytes *s, tt_bytes *table, tt_bytes *drop, int line) {
    if (table->len == 256) return tt_bytes_mapped(s, table->ptr, drop);
    tt_raise(TT_VALUE_ERROR, "translation table must be 256 characters long", line);
    return tt_no_str();
}

static tt_bytes tt_bytes_maketrans(tt_bytes *from, tt_bytes *to, int line) {
    if (from->len != to->len) {
        tt_raise(TT_VALUE_ERROR, "maketrans arguments must have same length", line);
        return tt_no_str();
    }
    tt_bytes r = tt_str_alloc(256, 256);
    for (int c = 0; c < 256; c++) r.ptr[c] = (char)c;
    for (int64_t i = 0; i < from->len; i++) r.ptr[(unsigned char)from->ptr[i]] = to->ptr[i];
    return r;
}

static tt_bytes tt_bytes_without_prefix(tt_bytes *s, tt_bytes *p, int line) {
    bool has = p->len <= s->len && memcmp(s->ptr, p->ptr, (size_t)p->len) == 0;
    return has ? tt_bytes_new(s->ptr + p->len, s->len - p->len) : tt_bytes_new(s->ptr, s->len);
}

static tt_bytes tt_bytes_without_suffix(tt_bytes *s, tt_bytes *p, int line) {
    bool has = p->len <= s->len && memcmp(s->ptr + s->len - p->len, p->ptr, (size_t)p->len) == 0;
    return has ? tt_bytes_new(s->ptr, s->len - p->len) : tt_bytes_new(s->ptr, s->len);
}

static bool tt_bytes_is_class(tt_bytes *s, int (*test)(int)) {
    for (int64_t i = 0; i < s->len; i++)
        if (!test((unsigned char)s->ptr[i])) return false;
    return s->len > 0;
}

static bool tt_bytes_is_alpha(tt_bytes *s, int line) { return tt_bytes_is_class(s, tt_isalpha); }
static bool tt_bytes_is_digit(tt_bytes *s, int line) { return tt_bytes_is_class(s, tt_isdigit); }
static bool tt_bytes_is_alnum(tt_bytes *s, int line) { return tt_bytes_is_class(s, tt_isalnum); }
static bool tt_bytes_is_space(tt_bytes *s, int line) { return tt_bytes_is_class(s, tt_isspace); }

static bool tt_bytes_is_ascii(tt_bytes *s, int line) {
    for (int64_t i = 0; i < s->len; i++)
        if ((unsigned char)s->ptr[i] >= 0x80) return false;
    return true;
}

static bool tt_bytes_is_cased(tt_bytes *s, bool lower) {
    bool cased = false;
    for (int64_t i = 0; i < s->len; i++) {
        int c = (unsigned char)s->ptr[i];
        if (lower ? tt_isupper(c) : tt_islower(c)) return false;
        cased = cased || (lower ? tt_islower(c) : tt_isupper(c));
    }
    return cased;
}

static bool tt_bytes_is_lower(tt_bytes *s, int line) { return tt_bytes_is_cased(s, true); }
static bool tt_bytes_is_upper(tt_bytes *s, int line) { return tt_bytes_is_cased(s, false); }

static int64_t tt_int_from_bytes(tt_bytes *b, int64_t little, bool is_signed, int line) {
    int64_t n = b->len;
    bool negative = is_signed && n > 0 && ((unsigned char)b->ptr[little ? n - 1 : 0] & 0x80);
    uint64_t acc = 0;
    for (int64_t k = 0; k < n; k++) {
        unsigned char c = (unsigned char)b->ptr[little ? n - 1 - k : k];
        if (negative) c = (unsigned char)~c;
        if (acc >> 56) {
            tt_too_big(line);
            return 0;
        }
        acc = (acc << 8) | c;
    }
    uint64_t magnitude = negative ? acc + 1 : acc;
    if (negative ? (magnitude == 0 || magnitude > 0x8000000000000000ULL) : magnitude > (uint64_t)INT64_MAX) {
        tt_too_big(line);
        return 0;
    }
    return negative ? (int64_t)(0 - magnitude) : (int64_t)magnitude;
}

static tt_bytes tt_int_to_bytes(int64_t x, int64_t length, int64_t little, bool is_signed, int line) {
    if (length < 0) {
        tt_raise(TT_VALUE_ERROR, "length argument must be non-negative", line);
        return tt_no_str();
    }
    if (x < 0 && !is_signed) {
        tt_raise(TT_OVERFLOW_ERROR, "can't convert negative int to unsigned", line);
        return tt_no_str();
    }
    uint64_t rest = x < 0 ? ~(uint64_t)x : (uint64_t)x;
    int64_t bits = rest ? 64 - __builtin_clzll(rest) : 0;
    bool sign_bit = is_signed && (length > 0 || (x < 0 && TT_PYTHON >= 313));
    if (length < 8 && bits + sign_bit > 8 * length) {
        tt_raise(TT_OVERFLOW_ERROR, "int too big to convert", line);
        return tt_no_str();
    }
    if (length == 0) return tt_bytes_new("", 0);
    tt_bytes r = tt_str_try(length, length, line);
    for (int64_t i = 0; i < r.len; i++) {
        unsigned char c = i < 8 ? (unsigned char)((uint64_t)x >> (8 * i)) : (x < 0 ? 0xff : 0);
        r.ptr[little ? i : length - 1 - i] = (char)c;
    }
    return r;
}
