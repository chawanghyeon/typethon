static void tt_repr_char(uint32_t c, char quote) {
    if (c == '\\' || c == (uint32_t)quote) { tt_out_char('\\'); tt_out_char((int)c); }
    else if (c == '\n') tt_out_text("\\n");
    else if (c == '\r') tt_out_text("\\r");
    else if (c == '\t') tt_out_text("\\t");
    else if (c < 0x20 || c == 0x7f) tt_out_format("\\x%02x", (unsigned)c);
    else if (c < 0x7f) tt_out_char((int)c);
    else if (!tt_in_ranges(c, tt_isprintable_ranges, TT_LEN(tt_isprintable_ranges) / 2)) {
        if (c <= 0xff) tt_out_format("\\x%02x", (unsigned)c);
        else if (c <= 0xffff) tt_out_format("\\u%04x", (unsigned)c);
        else tt_out_format("\\U%08x", (unsigned)c);
    }
}

static void tt_repr_str(tt_str *s) {
    bool single = false, dbl = false;
    for (int64_t i = 0; i < s->len; i++) { single |= s->ptr[i] == '\''; dbl |= s->ptr[i] == '"'; }
    char quote = single && !dbl ? '"' : '\'';
    tt_out_char(quote);
    int64_t b = 0, w;
    while (b < s->len) {
        uint32_t c = tt_char_at(s, b, &w);
        bool printable = c > 0x7f && tt_in_ranges(c, tt_isprintable_ranges, TT_LEN(tt_isprintable_ranges) / 2);
        if (printable) tt_out_put(s->ptr + b, (size_t)w);
        else tt_repr_char(c, quote);
        b += w;
    }
    tt_out_char(quote);
}

typedef struct {
    tt_str *text;
    void (*repr)(tt_str *);
    int64_t start, end;
} tt_shown;

static void tt_raise_repr(tt_error error, const char *msg, tt_shown s, int64_t limit, int line) {
    tt_text text = {0};
    tt_text *was = tt_capture(&text);
    tt_out_text(msg);
    size_t end = text.len;
    s.repr(s.text);
    tt_capture(was);
    for (int64_t n = 0; end < text.len && (n < limit || tt_is_continuation((unsigned char)text.ptr[end])); end++)
        n += !tt_is_continuation((unsigned char)text.ptr[end]);
    tt_raise_text(error, &text, end, line);
}

static void tt_key_error_str(tt_str *k, int line) {
    if (tt_unwinding) return;
    tt_raise_repr(TT_KEY_ERROR, "", (tt_shown){k, tt_repr_str, 0, k->len}, INT64_MAX, line);
    tt_raised.key = TT_STR_KEY;
    tt_keep(&tt_raised.key_str, *k, line);
}

static int tt_decimal(uint32_t c) {
    int64_t lo = tt_lower_bound(tt_decimal_zeros, TT_LEN(tt_decimal_zeros), 1, c + 1);
    return lo && c - tt_decimal_zeros[lo - 1] < 10 ? (int)(c - tt_decimal_zeros[lo - 1]) : -1;
}

#ifdef TT_UNICODE_INT
static bool tt_number_space(uint32_t c) { return c < 0x80 ? tt_isspace((int)c) : tt_is_space(c); }

static tt_shown tt_str_number(tt_str *s) {
    int64_t start = 0, end = s->len, w;
    while (start < end && tt_number_space(tt_char_at(s, start, &w))) start += w;
    while (end > start) {
        int64_t k = tt_char_before(s, end, start);
        if (!tt_number_space(tt_utf8_decode(s->ptr + k, end - k))) break;
        end = k;
    }
    return (tt_shown){s, tt_repr_str, start, end};
}

static tt_shown tt_bytes_number(tt_bytes *s, int line) {
    int64_t start = tt_bytes_is_ascii(s, line) ? tt_bytes_skip(s, 0, true) : s->len;
    int64_t end = start < s->len ? tt_bytes_skip_back(s, s->len, true) : start;
    return (tt_shown){s, tt_repr_bytes, start, end};
}

static void tt_bad_literal(tt_shown s, int64_t base, int line) {
    char msg[64];
    snprintf(msg, sizeof msg, "invalid literal for int() with base %lld: ", (long long)base);
    tt_raise_repr(TT_VALUE_ERROR, msg, s, 200, line);
}

static int tt_digit_value(uint32_t c) {
    int d = tt_decimal(c);
    if (d >= 0) return d;
    if (c < 0x80 && tt_isalpha((int)c)) return tt_tolower((int)c) - 'a' + 10;
    return 99;
}

static int64_t tt_base_prefix(tt_str *s, int64_t b, int64_t e, int64_t *base) {
    int64_t w = 0;
    if (b >= e || tt_decimal(tt_char_at(s, b, &w)) != 0 || b + w >= e) return b;
    int p = tt_tolower((unsigned char)s->ptr[b + w]);
    int64_t named = p == 'x' ? 16 : p == 'o' ? 8 : p == 'b' ? 2 : 0;
    if (!named || (*base != 0 && *base != named)) return b;
    *base = named;
    return b + w + 1;
}

#define TT_INT_DIGITS 4300

static bool tt_too_long(int64_t digits, int64_t base, int line) {
    if (digits <= TT_INT_DIGITS || (base & (base - 1)) == 0) return false;
    char msg[176];
    snprintf(msg, sizeof msg, "Exceeds the limit (%d digits) for integer string conversion: value has %lld digits; "
             "use sys.set_int_max_str_digits() to increase the limit", TT_INT_DIGITS, (long long)digits);
    tt_raise(TT_VALUE_ERROR, msg, line);
    return true;
}

static int64_t tt_parse_int(tt_shown number, int64_t given, int line) {
    if (given != 0 && (given < 2 || given > 36)) {
        tt_raise(TT_VALUE_ERROR, "int() base must be >= 2 and <= 36, or 0", line);
        return 0;
    }
    tt_str *s = number.text;
    int64_t base = given, b = number.start, w, e = number.end;
    bool neg = false;
    if (b < e && (s->ptr[b] == '+' || s->ptr[b] == '-')) {
        neg = s->ptr[b] == '-';
        b++;
    }
    int64_t first = tt_base_prefix(s, b, e, &base);
    bool prefixed = first > b, digit = prefixed, zero_led = false, big = false;
    int64_t digits = 0;
    base = base ? base : 10;
    uint64_t limit = neg ? 9223372036854775808ULL : 9223372036854775807ULL, v = 0;
    for (b = first; b < e; b += w) {
        uint32_t c = tt_char_at(s, b, &w);
        if (c == '_' && digit && b + 1 < e) {
            digit = false;
            continue;
        }
        int d = tt_digit_value(c);
        if (d >= base) {
            bool counted = TT_PYTHON < 312 && c != '_' && digit;
            if (!counted || !tt_too_long(digits, base, line)) tt_bad_literal(number, given, line);
            return 0;
        }
        big = big || v > (limit - (uint64_t)d) / (uint64_t)base;
        zero_led |= !digits && d == 0 && given == 0 && !prefixed;
        if (!big) v = v * (uint64_t)base + (uint64_t)d;
        digit = true;
        digits++;
    }
    if (tt_too_long(digits, base, line)) return 0;
    if (!digits || (zero_led && v != 0)) {
        tt_bad_literal(number, given, line);
        return 0;
    }
    if (big) {
        tt_too_big(line);
        return 0;
    }
    return neg ? (int64_t)(0 - v) : (int64_t)v;
}

static void tt_hex_number(tt_str *s, uint8_t out[16], int line) {
    tt_shown number = tt_str_number(s);
    int64_t base = 16, b = number.start, w, e = number.end;
    b += b < e && s->ptr[b] == '+';
    int64_t signed_at = b;
    b = tt_base_prefix(s, b, e, &base);
    bool digit = b > signed_at, any = false;
    __uint128_t v = 0;
    for (; b < e; b += w) {
        uint32_t c = tt_char_at(s, b, &w);
        if (c == '_' && digit && b + 1 < e) {
            digit = false;
            continue;
        }
        int d = tt_digit_value(c);
        if (d >= base) break;
        v = v << 4 | (unsigned)d;
        digit = any = true;
    }
    if (b < e || !any) tt_bad_literal(number, base, line);
    for (int i = 15; i >= 0; i--, v >>= 8) out[i] = (uint8_t)v;
}

static tt_str tt_as_ascii(tt_str *s) {
    tt_str r = tt_str_alloc(s->chars, s->chars);
    int64_t w;
    for (int64_t b = 0, n = 0; b < s->len; b += w, n++) {
        uint32_t c = tt_char_at(s, b, &w);
        int d = c < 0x80 ? -1 : tt_decimal(c);
        r.ptr[n] = c < 0x80 ? (char)c : d >= 0 ? (char)('0' + d) : tt_is_space(c) ? ' ' : '?';
    }
    return r;
}

static bool tt_plain_int(const tt_str *s, int64_t base, int64_t *value) {
    bool negative = s->len > 0 && s->ptr[0] == '-';
    uint64_t v = 0;
    if (base != 10 || s->len - negative < 1 || s->len > 18) return false;
    for (int64_t i = negative; i < s->len; i++) {
        unsigned digit = (unsigned)(unsigned char)s->ptr[i] - '0';
        if (digit > 9) return false;
        v = v * 10 + digit;
    }
    *value = negative ? -(int64_t)v : (int64_t)v;
    return true;
}

static int64_t tt_str_to_int(tt_str *s, int64_t base, int line) {
    int64_t value;
    return tt_plain_int(s, base, &value) ? value : tt_parse_int(tt_str_number(s), base, line);
}

static int64_t tt_bytes_to_int(tt_bytes *s, int64_t base, int line) {
    int64_t value;
    return tt_plain_int(s, base, &value) ? value : tt_parse_int(tt_bytes_number(s, line), base, line);
}

static bool tt_ascii_word(const char *p, const char *word) {
    while (*word && tt_tolower((unsigned char)*p) == *word) { p++; word++; }
    return !*word && !*p;
}

static bool tt_float_syntax(const char *p) {
    if (*p == '+' || *p == '-') p++;
    if (tt_ascii_word(p, "inf") || tt_ascii_word(p, "infinity") || tt_ascii_word(p, "nan")) return true;
    int64_t digits = 0;
    while (tt_isdigit((unsigned char)*p)) { p++; digits++; }
    if (*p == '.') for (p++; tt_isdigit((unsigned char)*p); p++) digits++;
    if (!digits) return false;
    if (*p == 'e' || *p == 'E') {
        p++;
        if (*p == '+' || *p == '-') p++;
        if (!tt_isdigit((unsigned char)*p)) return false;
        while (tt_isdigit((unsigned char)*p)) p++;
    }
    return !*p;
}

static double tt_parse_float(tt_shown number, int line) {
    tt_str *s = number.text;
    int64_t b = number.start, w, e = number.end, n = 0;
    char *p = tt_alloc((size_t)tt_size(e - b, 1, 1));
    bool ok = true;
    for (; ok && b < e; b += w) {
        uint32_t c = tt_char_at(s, b, &w);
        int d = tt_decimal(c);
        int64_t after;
        bool split = c == '_' && n && tt_isdigit((unsigned char)p[n - 1]) && b + w < e;
        if (d >= 0) p[n++] = (char)('0' + d);
        else if (!split || tt_decimal(tt_char_at(s, b + w, &after)) < 0) { ok = c > 0 && c < 0x80; p[n++] = (char)c; }
    }
    p[n] = 0;
    ok = ok && tt_float_syntax(p);
    double v = ok ? tt_text_float(p) : 0.0;
    if (!ok) tt_raise_repr(TT_VALUE_ERROR, "could not convert string to float: ", number, INT64_MAX, line);
    tt_free(p);
    return v;
}

static double tt_str_to_float(tt_str *s, int line) { return tt_parse_float(tt_str_number(s), line); }
static double tt_bytes_to_float(tt_bytes *s, int line) { return tt_parse_float(tt_bytes_number(s, line), line); }
#endif

#ifdef TT_UNICODE_CASE
typedef struct {
    const uint32_t *keys, *spans;
    const char *pool, *ascii;
    int64_t n;
    bool sigma;
} tt_case_map;

typedef enum { TT_CASE_ALL, TT_CASE_CAPITALIZE, TT_CASE_TITLE } tt_case_kind;

#define TT_CASE_MAP(name, sigma) \
    static const tt_case_map tt_##name##_map = {tt_##name##_keys, tt_##name##_spans, tt_##name##_pool, \
                                                tt_##name##_ascii, TT_LEN(tt_##name##_keys), sigma}

#ifdef TT_UNICODE_MAP_UPPER
TT_CASE_MAP(upper, false);
#endif
#ifdef TT_UNICODE_MAP_LOWER
TT_CASE_MAP(lower, true);
#endif
#ifdef TT_UNICODE_MAP_SWAPCASE
TT_CASE_MAP(swapcase, true);
#endif
#ifdef TT_UNICODE_MAP_CASEFOLD
TT_CASE_MAP(casefold, false);
#endif
#ifdef TT_UNICODE_MAP_TITLE
TT_CASE_MAP(title, false);
#endif

static bool tt_is_cased(uint32_t c) { return tt_in_ranges(c, tt_cased_ranges, TT_LEN(tt_cased_ranges) / 2); }

static bool tt_cased_near(tt_str *s, int64_t b, int step) {
    int64_t w;
    while (step < 0 ? b > 0 : b < s->len) {
        if (step < 0) b = tt_char_before(s, b, 0);
        uint32_t c = tt_char_at(s, b, &w);
        if (step > 0) b += w;
        if (!tt_in_ranges(c, tt_case_ignorable_ranges, TT_LEN(tt_case_ignorable_ranges) / 2)) return tt_is_cased(c);
    }
    return false;
}

static const char *tt_mapped(uint32_t c, tt_str *s, int64_t b, int64_t w, const tt_case_map *m, int64_t *len) {
    if (m->sigma && c == 0x3a3) {
        *len = 2;
        return tt_cased_near(s, b, -1) && !tt_cased_near(s, b + w, 1) ? "\xcf\x82" : "\xcf\x83";
    }
    int64_t lo = tt_lower_bound(m->keys, m->n, 1, c);
    if (lo < m->n && m->keys[lo] == c) { *len = m->spans[lo] & 0xff; return m->pool + (m->spans[lo] >> 8); }
    *len = w;
    return s->ptr + b;
}

static const tt_case_map *tt_case_pick(tt_case_kind kind, int64_t i, bool after_cased, const tt_case_map *first,
                                       const tt_case_map *rest) {
    if (kind == TT_CASE_CAPITALIZE) return i == 0 ? first : rest;
    return kind == TT_CASE_TITLE && after_cased ? rest : first;
}

static tt_str tt_recase(tt_str *s, tt_case_kind kind, const tt_case_map *first, const tt_case_map *rest) {
    bool narrow = s->len == s->chars, after_cased = false;
    tt_str r = narrow ? tt_str_alloc(s->len, s->len) : tt_str_known("", 0, 0);
    int64_t w;
    for (int64_t b = 0, i = 0; b < s->len; b += w, i++) {
        int64_t len = 1;
        uint32_t c = tt_char_at(s, b, &w);
        const tt_case_map *m = tt_case_pick(kind, i, after_cased, first, rest);
        after_cased = kind == TT_CASE_TITLE && (c < 0x80 ? tt_isalpha((int)c) != 0 : tt_is_cased(c));
        char ascii = c < 0x80 ? m->ascii[c] : 0;
        const char *src = c < 0x80 ? &ascii : tt_mapped(c, s, b, w, m, &len);
        if (narrow) r.ptr[b] = ascii;
        else {
            tt_str piece = tt_str_view(src, len);
            tt_str_push(&r, &piece);
        }
    }
    return r;
}
#endif

static tt_str tt_ascii_recase(tt_str *s, char first) {
    tt_str r = tt_str_alloc(s->len, s->len);
    for (int64_t i = 0; i < s->len; i++) {
        unsigned char c = (unsigned char)s->ptr[i];
        r.ptr[i] = (char)(c ^ ((unsigned char)(c - first) < 26 ? 0x20 : 0));
    }
    return r;
}

#ifdef TT_UNICODE_UPPER
static tt_str tt_str_upper(tt_str *s) {
    return s->len == s->chars ? tt_ascii_recase(s, 'a') : tt_recase(s, TT_CASE_ALL, &tt_upper_map, NULL);
}
#endif

#ifdef TT_UNICODE_LOWER
static tt_str tt_str_lower(tt_str *s) {
    return s->len == s->chars ? tt_ascii_recase(s, 'A') : tt_recase(s, TT_CASE_ALL, &tt_lower_map, NULL);
}
#endif

#ifdef TT_UNICODE_SWAPCASE
static tt_str tt_str_swapcase(tt_str *s) { return tt_recase(s, TT_CASE_ALL, &tt_swapcase_map, NULL); }
#endif

#ifdef TT_UNICODE_CASEFOLD
static tt_str tt_str_casefold(tt_str *s) {
    return s->len == s->chars ? tt_ascii_recase(s, 'A') : tt_recase(s, TT_CASE_ALL, &tt_casefold_map, NULL);
}
#endif

#ifdef TT_UNICODE_TITLE
static tt_str tt_str_title(tt_str *s) { return tt_recase(s, TT_CASE_TITLE, &tt_title_map, &tt_lower_map); }
#endif

#ifdef TT_UNICODE_CAPITALIZE
static tt_str tt_str_capitalize(tt_str *s) { return tt_recase(s, TT_CASE_CAPITALIZE, &tt_title_map, &tt_lower_map); }
#endif

#ifdef TT_UNICODE_CASED
typedef enum { TT_ALL_LOWER, TT_ALL_UPPER, TT_ALL_TITLE } tt_cased_kind;

static bool tt_str_cased(tt_str *s, tt_cased_kind kind) {
    bool cased = false, after_cased = false;
    int64_t b = 0, w;
    while (b < s->len) {
        uint32_t c = tt_char_at(s, b, &w);
        b += w;
        bool upper = tt_char_isupper(c), lower = tt_char_islower(c), title = tt_char_title(c);
        if (kind != TT_ALL_TITLE) {
            if (kind == TT_ALL_LOWER ? upper || title : lower || title) return false;
            cased |= kind == TT_ALL_LOWER ? lower : upper;
        } else if (upper || title || lower) {
            if ((upper || title) == after_cased) return false;
            after_cased = cased = true;
        } else after_cased = false;
    }
    return cased;
}
#endif

#ifdef TT_UNICODE_ISLOWER
static bool tt_str_islower(tt_str *s) { return tt_str_cased(s, TT_ALL_LOWER); }
#endif

#ifdef TT_UNICODE_ISUPPER
static bool tt_str_isupper(tt_str *s) { return tt_str_cased(s, TT_ALL_UPPER); }
#endif

#ifdef TT_UNICODE_ISTITLE
static bool tt_str_istitle(tt_str *s) { return tt_str_cased(s, TT_ALL_TITLE); }
#endif

#ifdef TT_UNICODE_ISIDENTIFIER
static bool tt_str_isidentifier(tt_str *s) {
    int64_t b = 0, w;
    for (bool start = true; b < s->len; start = false) {
        uint32_t c = tt_char_at(s, b, &w);
        b += w;
        if (!(start ? tt_char_xid_start(c) : tt_char_xid_continue(c))) return false;
    }
    return s->len > 0;
}
#endif

#ifdef TT_UNICODE_ISPRINTABLE
static bool tt_str_isprintable(tt_str *s) {
    int64_t b = 0, w;
    while (b < s->len) {
        uint32_t c = tt_char_at(s, b, &w);
        b += w;
        bool printable = c < 0x80 ? c >= 0x20 && c != 0x7f : tt_in_ranges(c, tt_isprintable_ranges, TT_LEN(tt_isprintable_ranges) / 2);
        if (!printable) return false;
    }
    return true;
}
#endif
