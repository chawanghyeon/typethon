#ifdef TT_UNICODE_REPR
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

static void tt_raise_repr(tt_error error, const char *msg, tt_str *s, int64_t limit, int line) {
    tt_text text = {0};
    tt_text *was = tt_capture(&text);
    tt_out_text(msg);
    size_t end = text.len;
    tt_repr_str(s);
    tt_capture(was);
    for (int64_t n = 0; end < text.len && (n < limit || tt_is_continuation((unsigned char)text.ptr[end])); end++)
        n += !tt_is_continuation((unsigned char)text.ptr[end]);
    tt_raise_text(error, &text, end, line);
}

static void tt_key_error_str(tt_str *k, int line) {
    if (tt_unwinding) return;
    tt_raise_repr(TT_KEY_ERROR, "", k, INT64_MAX, line);
    tt_raised.key = TT_STR_KEY;
    tt_keep(&tt_raised.key_str, *k, line);
}
#endif

#ifdef TT_UNICODE_INT
static int tt_decimal(uint32_t c) {
    int64_t lo = tt_lower_bound(tt_decimal_zeros, TT_LEN(tt_decimal_zeros), 1, c + 1);
    return lo && c - tt_decimal_zeros[lo - 1] < 10 ? (int)(c - tt_decimal_zeros[lo - 1]) : -1;
}

static void tt_bad_literal(tt_str *s, int line) { tt_raise_repr(TT_VALUE_ERROR, TT_INT_LITERAL, s, 200, line); }

static int64_t tt_str_to_int(tt_str *s, int line) {
    int64_t b = tt_skip(s, 0, true), w, e = tt_strip_end(s, NULL, b, s->len);
    bool neg = false;
    if (b < e && (s->ptr[b] == '+' || s->ptr[b] == '-')) {
        neg = s->ptr[b] == '-';
        b++;
    }
    uint64_t limit = neg ? 9223372036854775808ULL : 9223372036854775807ULL, v = 0;
    bool digit = false;
    for (; b < e; b += w) {
        uint32_t c = tt_char_at(s, b, &w);
        if (c == '_' && digit && b + 1 < e) {
            digit = false;
            continue;
        }
        int d = tt_decimal(c);
        if (d < 0) {
            tt_bad_literal(s, line);
            return 0;
        }
        if (v > (limit - (uint64_t)d) / 10) {
            tt_too_big(line);
            return 0;
        }
        v = v * 10 + (uint64_t)d;
        digit = true;
    }
    if (!digit) {
        tt_bad_literal(s, line);
        return 0;
    }
    return neg ? (int64_t)(0 - v) : (int64_t)v;
}

static bool tt_ascii_word(const char *p, const char *word) {
    while (*word && tolower((unsigned char)*p) == *word) { p++; word++; }
    return !*word && !*p;
}

static bool tt_float_syntax(const char *p) {
    if (*p == '+' || *p == '-') p++;
    if (tt_ascii_word(p, "inf") || tt_ascii_word(p, "infinity") || tt_ascii_word(p, "nan")) return true;
    int64_t digits = 0;
    while (isdigit((unsigned char)*p)) { p++; digits++; }
    if (*p == '.') for (p++; isdigit((unsigned char)*p); p++) digits++;
    if (!digits) return false;
    if (*p == 'e' || *p == 'E') {
        p++;
        if (*p == '+' || *p == '-') p++;
        if (!isdigit((unsigned char)*p)) return false;
        while (isdigit((unsigned char)*p)) p++;
    }
    return !*p;
}

static double tt_str_to_float(tt_str *s, int line) {
    int64_t b = tt_skip(s, 0, true), w, e = tt_strip_end(s, NULL, b, s->len), n = 0;
    char *p = tt_alloc((size_t)tt_size(e - b, 1, 1));
    bool ok = true;
    for (; ok && b < e; b += w) {
        uint32_t c = tt_char_at(s, b, &w);
        int d = tt_decimal(c);
        int64_t after;
        bool split = c == '_' && n && isdigit((unsigned char)p[n - 1]) && b + w < e;
        if (d >= 0) p[n++] = (char)('0' + d);
        else if (!split || tt_decimal(tt_char_at(s, b + w, &after)) < 0) { ok = c > 0 && c < 0x80; p[n++] = (char)c; }
    }
    p[n] = 0;
    ok = ok && tt_float_syntax(p);
    double v = ok ? strtod(p, NULL) : 0.0;
    if (!ok) tt_raise_repr(TT_VALUE_ERROR, "could not convert string to float: ", s, INT64_MAX, line);
    tt_free(p);
    return v;
}
#endif

#ifdef TT_UNICODE_CASE
static bool tt_cased_near(tt_str *s, int64_t b, int step) {
    int64_t w;
    while (step < 0 ? b > 0 : b < s->len) {
        if (step < 0) b = tt_char_before(s, b, 0);
        uint32_t c = tt_char_at(s, b, &w);
        if (step > 0) b += w;
        if (!tt_in_ranges(c, tt_case_ignorable_ranges, TT_LEN(tt_case_ignorable_ranges) / 2)) return tt_in_ranges(c, tt_cased_ranges, TT_LEN(tt_cased_ranges) / 2);
    }
    return false;
}

static const char *tt_mapped(uint32_t c, tt_str *s, int64_t b, int64_t w, const uint32_t *keys, const uint32_t *spans,
                             const char *pool, int64_t n, bool lower, int64_t *len) {
    if (lower && c == 0x3a3) {
        *len = 2;
        return tt_cased_near(s, b, -1) && !tt_cased_near(s, b + w, 1) ? "\xcf\x82" : "\xcf\x83";
    }
    int64_t lo = tt_lower_bound(keys, n, 1, c);
    if (lo < n && keys[lo] == c) { *len = spans[lo] & 0xff; return pool + (spans[lo] >> 8); }
    *len = w;
    return s->ptr + b;
}

static tt_str tt_recase(tt_str *s, const uint32_t *keys, const uint32_t *spans, const char *pool, int64_t n,
                        bool lower) {
    tt_str r = tt_str_known("", 0, 0);
    int64_t w, len;
    for (int64_t b = 0; b < s->len; b += w) {
        const char *src = tt_mapped(tt_char_at(s, b, &w), s, b, w, keys, spans, pool, n, lower, &len);
        tt_str piece = tt_str_view(src, len);
        tt_str_push(&r, &piece);
    }
    return r;
}
#endif

#ifdef TT_UNICODE_UPPER
static tt_str tt_str_upper(tt_str *s) {
    return tt_recase(s, tt_upper_keys, tt_upper_spans, tt_upper_pool, TT_LEN(tt_upper_keys), false);
}
#endif

#ifdef TT_UNICODE_LOWER
static tt_str tt_str_lower(tt_str *s) {
    return tt_recase(s, tt_lower_keys, tt_lower_spans, tt_lower_pool, TT_LEN(tt_lower_keys), true);
}
#endif
