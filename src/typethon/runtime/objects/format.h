static int64_t tt_flog10_pow2(int64_t e) { return (e * 661971961083LL) >> 41; }
static int64_t tt_flog10_three_quarters_pow2(int64_t e) { return (e * 661971961083LL - 274743187321LL) >> 41; }
static int64_t tt_flog2_pow10(int64_t e) { return (e * 913124641741LL) >> 38; }

static uint64_t tt_round_odd(const uint64_t *g, uint64_t cp) {
    uint64_t x1 = (uint64_t)(((unsigned __int128)g[1] * cp) >> 64);
    unsigned __int128 y = (unsigned __int128)g[0] * cp;
    uint64_t z = ((uint64_t)y >> 1) + x1;
    return ((uint64_t)(y >> 64) + (z >> 63)) | (((z & INT64_MAX) + INT64_MAX) >> 63);
}

static uint64_t tt_schubfach(double v, int64_t *k) {
    uint64_t bits;
    memcpy(&bits, &v, sizeof bits);
    int64_t q = (int64_t)(bits >> 52) - 1075;
    uint64_t c = (bits & ((1ULL << 52) - 1)) | 1ULL << 52, out = c & 1, cb = c << 2, cbr = cb + 2, cbl = cb - 2;
    *k = tt_flog10_pow2(q);
    if (c == 1ULL << 52) {
        cbl = cb - 1;
        *k = tt_flog10_three_quarters_pow2(q);
    }
    int64_t h = q + tt_flog2_pow10(-*k) + 2;
    const uint64_t *g = tt_pow10[*k + 324];
    uint64_t vb = tt_round_odd(g, cb << h), vbl = tt_round_odd(g, cbl << h), vbr = tt_round_odd(g, cbr << h);
    uint64_t s = vb >> 2, sp10 = s / 10 * 10, tp10 = sp10 + 10, t = s + 1;
    bool upin = vbl + out <= sp10 << 2, wpin = (tp10 << 2) + out <= vbr;
    if (upin != wpin) return upin ? sp10 : tp10;
    bool uin = vbl + out <= s << 2, win = (t << 2) + out <= vbr;
    if (uin != win) return uin ? s : t;
    uint64_t twice = (s + t) << 1;
    return vb < twice || (vb == twice && (s & 1) == 0) ? s : t;
}

static int tt_put_digits(char *out, uint64_t d, int width) {
    char buf[24];
    tt_str shown = tt_int_text(buf, (int64_t)d);
    int zeros = width > shown.len ? width - (int)shown.len : 0;
    for (int i = 0; i < zeros; i++) out[i] = '0';
    return (int)tt_put(out, zeros, shown.ptr, shown.len);
}

static uint64_t tt_shortest(double ax, int64_t *k) {
    double thousands = ax * 1000;
    if (thousands < 1e15 && ax >= 1e-3) {
        int64_t whole = (int64_t)(thousands + 0.5);
        *k = -3;
        if ((double)whole / 1000 == ax) return (uint64_t)whole;
    }
    return tt_schubfach(ax, k);
}

enum { TT_DIGITS = 24 };

static int tt_shortest_digits(double ax, char digits[TT_DIGITS], int *count) {
    char buf[40];
    if (ax >= DBL_MIN) {
        int64_t k;
        uint64_t d = tt_shortest(ax, &k);
        for (; d % 10000 == 0; d /= 10000) k += 4;
        for (; d % 10 == 0; d /= 10) k++;
        *count = tt_put_digits(digits, d, 1);
        return (int)k + *count - 1;
    }
    for (int p = 1;; p++) {
        tt_plain_point(buf, snprintf(buf, sizeof buf, "%.*e", p - 1, ax));
        double near = tt_text_float(buf);
        int exponent = atoi(strchr(buf, 'e') + 1);
        long long m = 0;
        for (char *c = buf; *c != 'e'; c++)
            if (*c != '.') m = m * 10 + (*c - '0');
        if (near != ax) {
            m += near < ax ? 1 : -1;
            snprintf(buf, sizeof buf, "%llde%d", m, exponent - (p - 1));
            if (tt_text_float(buf) != ax) continue;
        }
        int n = snprintf(digits, TT_DIGITS, "%lld", m);
        exponent += n - p;
        while (n > 1 && digits[n - 1] == '0') n--;
        *count = n;
        return exponent;
    }
}

static int tt_format_float(char *buf, size_t size, double x) {
    if (!isfinite(x)) return snprintf(buf, size, isnan(x) ? "nan" : x > 0 ? "inf" : "-inf");
    char digits[TT_DIGITS];
    int n, exponent = tt_shortest_digits(fabs(x), digits, &n), at = 0;
    TT_KNOWN(n > 0 && n < TT_DIGITS && exponent > -400 && exponent < 400);
    if (signbit(x)) buf[at++] = '-';
    if (exponent < -4 || exponent >= 16) {
        buf[at++] = digits[0];
        if (n > 1) buf[at++] = '.';
        at = (int)tt_put(buf, at, digits + 1, n - 1);
        buf[at++] = 'e';
        buf[at++] = exponent < 0 ? '-' : '+';
        at += tt_put_digits(buf + at, (uint64_t)abs(exponent), 2);
    } else if (exponent < 0) {
        buf[at++] = '0';
        buf[at++] = '.';
        for (int i = 1; i < -exponent; i++) buf[at++] = '0';
        at = (int)tt_put(buf, at, digits, n);
    } else {
        memcpy(buf + at, "0000000000000000", 16);
        tt_put(buf, at, digits, n <= exponent ? n : exponent + 1);
        at += exponent + 1;
        buf[at++] = '.';
        if (n > exponent + 1) at = (int)tt_put(buf, at, digits + exponent + 1, n - exponent - 1);
        else buf[at++] = '0';
    }
    buf[at] = '\0';
    return at;
}

static tt_str tt_float_text(char buf[64], double x) {
    return tt_ascii_view(buf, tt_format_float(buf, 64, x));
}

static tt_str tt_str_from_int(int64_t x) {
    char buf[24];
    tt_str text = tt_int_text(buf, x);
    return tt_copy_str(&text);
}

static tt_str tt_str_from_float(double x) {
    char buf[64];
    tt_str text = tt_float_text(buf, x);
    return tt_copy_str(&text);
}

static tt_str tt_str_from_bool(bool x) {
    tt_str text = tt_bool_text(x);
    return tt_copy_str(&text);
}

static int64_t tt_fmt_digits(tt_str *s, int every, int64_t *end) {
    int64_t b = (s->len && (s->ptr[0] == '-' || s->ptr[0] == '+' || s->ptr[0] == ' ')) ? 1 : 0;
    if (b + 1 < s->len && s->ptr[b] == '0' && strchr("bBoOxX", s->ptr[b + 1])) b += 2;
    int64_t e = b;
    while (e < s->len && (every == 4 ? tt_isxdigit((unsigned char)s->ptr[e]) : tt_isdigit((unsigned char)s->ptr[e]))) e++;
    *end = e;
    return b;
}

static tt_str tt_fmt_spread(tt_str s, char sep, int every, int64_t b, int64_t e) {
    int64_t n = e - b, extra = n > 0 ? (n - 1) / every : 0;
    if (!sep || extra == 0) return s;
    tt_str r = tt_str_alloc(tt_size(s.len, 1, extra), s.chars + extra);
    int64_t at = tt_put(r.ptr, 0, s.ptr, b);
    for (int64_t i = b; i < e; i++) {
        if (i > b && (e - i) % every == 0) r.ptr[at++] = sep;
        r.ptr[at++] = s.ptr[i];
    }
    tt_put(r.ptr, at, s.ptr + e, s.len - e);
    tt_drop_str(&s);
    return r;
}

static tt_str tt_fmt_group(tt_str s, char sep, int every) {
    int64_t e, b = tt_fmt_digits(&s, every, &e);
    return tt_fmt_spread(s, sep, every, b, e);
}

static tt_str tt_fmt_trim(tt_str s, bool keep_digit) {
    char *e = memchr(s.ptr, 'e', (size_t)s.len);
    if (!e) e = memchr(s.ptr, 'E', (size_t)s.len);
    int64_t end = e ? e - s.ptr : s.len, cut = end;
    if (!memchr(s.ptr, '.', (size_t)end)) return s;
    while (cut > 0 && s.ptr[cut - 1] == '0') cut--;
    if (s.ptr[cut - 1] == '.') cut = keep_digit ? cut + 1 : cut - 1;
    memmove(s.ptr + cut, s.ptr + end, (size_t)(s.len - end));
    s.len -= end - cut;
    s.chars -= end - cut;
    return s;
}

static tt_str tt_fmt_units(const char *head, bool alt, int64_t digits, uint64_t units, bool negative) {
    char buf[24];
    int64_t len = tt_put_digits(buf, units, (int)digits + 1), at = 0;
    bool point = digits > 0 || alt;
    tt_str s = tt_str_alloc(tt_size(len, 1, 6), len + point + (negative || head[0]));
    if (negative || head[0]) s.ptr[at++] = negative ? '-' : head[0];
    at = tt_put(s.ptr, at, buf, len - digits);
    if (point) s.ptr[at++] = '.';
    s.len = tt_put(s.ptr, at, buf + len - digits, digits);
    return s;
}

static tt_str tt_fmt_printf(const char *head, bool alt, int64_t digits, char conv, double x) {
    uint64_t units;
    if ((conv == 'f' || conv == 'F') && tt_in_units(fabs(x), digits, &units))
        return tt_fmt_units(head, alt, digits, units, signbit(x));
    char fmt[32];
    snprintf(fmt, sizeof fmt, "%%%s%s.%lld%c", head, alt ? "#" : "", (long long)digits, conv);
    int n = snprintf(NULL, 0, fmt, x);
    tt_str s = tt_str_alloc(tt_size(n, 1, 3), n);
    n = tt_plain_point(s.ptr, snprintf(s.ptr, (size_t)n + 1, fmt, x));
    s.len = s.chars = n;
    return s;
}

static int tt_fmt_exponent(double v, int64_t p) {
    double ax = fabs(v);
    if (ax == 0) return 0;
    if (ax >= 1e-4 && p < 18) {
        uint64_t units;
        for (int x = (int)tt_flog10_pow2(ilogb(ax)); tt_in_units(ax, p - 1 - x, &units); x++)
            if (units < tt_ten_to(p)) return x;
    }
    tt_str probe = tt_fmt_printf("", false, p - 1, 'e', v);
    int x = atoi(memchr(probe.ptr, 'e', (size_t)probe.len) + 1);
    tt_drop_str(&probe);
    return x;
}

static tt_str tt_fmt_general(double v, char type, int64_t p, const char *head, bool alt) {
    if (p == 0) p = 1;
    int x = tt_fmt_exponent(v, p);
    if (x < -4 || x >= (type ? p : p - 1)) {
        tt_str s = tt_fmt_printf(head, alt, p - 1, type == 'G' ? 'E' : 'e', v);
        return alt ? s : tt_fmt_trim(s, false);
    }
    tt_str s = tt_fmt_printf(head, alt, p - 1 - x, 'f', v);
    return alt ? s : tt_fmt_trim(s, !type);
}

static tt_str tt_fmt_float(double v, char type, int64_t prec, char sign, bool alt, char sep) {
    char head[8] = "";
    if (sign == '+' || sign == ' ') head[0] = sign;
    if (isnan(v)) {
        char buf[8];
        int n = snprintf(buf, sizeof buf, "%s%s%s", head, strchr("EFG", type) && type ? "NAN" : "nan", type == '%' ? "%" : "");
        TT_KNOWN(n > 0 && n < (int)sizeof buf);
        return tt_str_new(buf, n);
    }
    tt_str s;
    if (!type && prec < 0) {
        tt_str r = tt_str_from_float(v);
        char *e = alt ? memchr(r.ptr, 'e', (size_t)r.len) : NULL;
        if (e && !memchr(r.ptr, '.', (size_t)(e - r.ptr))) {
            tt_str d = tt_str_alloc(tt_size(r.len, 1, 1), r.chars + 1);
            int64_t k = tt_put(d.ptr, 0, r.ptr, e - r.ptr);
            d.ptr[k] = '.';
            tt_put(d.ptr, k + 1, r.ptr + k, r.len - k);
            tt_drop_str(&r);
            r = d;
        }
        if (!head[0] || v < 0 || (v == 0 && signbit(v))) s = r;
        else {
            s = tt_str_alloc(tt_size(r.len, 1, 1), r.chars + 1);
            s.ptr[0] = head[0];
            tt_put(s.ptr, 1, r.ptr, r.len);
            tt_drop_str(&r);
        }
    } else if ((!type || type == 'g' || type == 'G') && !isinf(v)) {
        s = tt_fmt_general(v, type, prec < 0 ? 6 : prec, head, alt);
    } else {
        char conv = type == '%' || !type ? 'f' : type;
        s = tt_fmt_printf(head, alt, prec < 0 ? 6 : prec, conv, type == '%' ? v * 100.0 : v);
        if (type == '%') {
            s.ptr[s.len++] = '%';
            s.chars++;
        }
    }
    return sep ? tt_fmt_group(s, sep, 3) : s;
}

static tt_str tt_fmt_int(int64_t v, char type, char sign, bool alt, char sep, int line) {
    char buf[96];
    int64_t at = sizeof buf;
    if (type == 'c') {
        if (v >= 0 && v <= 0x10FFFF) return tt_encode_char(v, line);
        tt_raise(TT_OVERFLOW_ERROR, "%c arg not in range(0x110000)", line);
        return tt_no_str();
    }
    int base = type == 'b' ? 2 : type == 'o' ? 8 : (type == 'x' || type == 'X') ? 16 : 10;
    const char *digits = type == 'X' ? "0123456789ABCDEF" : "0123456789abcdef";
    uint64_t u = tt_magnitude(v);
    do {
        buf[--at] = digits[u % (uint64_t)base];
        u /= (uint64_t)base;
    } while (u);
    if (alt && base != 10) {
        buf[--at] = type == 'X' ? 'X' : type == 'x' ? 'x' : type;
        buf[--at] = '0';
    }
    if (v < 0) buf[--at] = '-';
    else if (sign == '+' || sign == ' ') buf[--at] = sign;
    tt_str s = tt_str_new(buf + at, (int64_t)sizeof buf - at);
    return sep ? tt_fmt_group(s, sep, base == 10 ? 3 : 4) : s;
}

static tt_str tt_fmt_cut(tt_str s, int64_t prec) {
    if (prec < 0) return s;
    if (prec >= s.chars) return s;
    s.len = tt_str_offset(&s, s.chars, prec);
    s.chars = prec;
    return s;
}

static tt_str tt_pad_around(tt_str s, const char *fill, int64_t fill_len, int64_t k, int64_t left, int64_t pad,
                            int line) {
    if (!tt_size_fits(s.len, pad, fill_len, line)) {
        tt_drop_bytes(&s);
        return tt_no_str();
    }
    tt_str r = tt_str_try(tt_size(s.len, pad, fill_len), s.chars + pad, line);
    if (!r.len) {
        tt_drop_bytes(&s);
        return r;
    }
    int64_t at = tt_put(r.ptr, 0, s.ptr, k);
    for (int64_t i = 0; i < left; i++) at = tt_put(r.ptr, at, fill, fill_len);
    at = tt_put(r.ptr, at, s.ptr + k, s.len - k);
    for (int64_t i = left; i < pad; i++) at = tt_put(r.ptr, at, fill, fill_len);
    tt_drop_bytes(&s);
    return r;
}

static tt_str tt_fmt_pad(tt_str s, const char *fill, int64_t fill_len, char align, int64_t width, int line) {
    int64_t n = tt_str_len(&s);
    if (n >= width) return s;
    int64_t pad = width - n, left = align == '<' ? 0 : align == '^' ? pad / 2 : pad, k = 0;
    if (align == '=') {
        if (s.len && strchr("+- ", s.ptr[0])) k = 1;
        if (k + 1 < s.len && s.ptr[k] == '0' && strchr("bBoOxX", s.ptr[k + 1])) k += 2;
    }
    return tt_pad_around(s, fill, fill_len, k, left, pad, line);
}

static tt_str tt_str_justify(tt_str *s, int64_t width, tt_str *fill, char how, int line) {
    if (tt_str_len(fill) != 1) {
        tt_raise(TT_TYPE_ERROR, "The fill character must be exactly one character long", line);
        return tt_no_str();
    }
    int64_t n = tt_str_len(s);
    if (n >= width) return tt_copy_str(s);
    int64_t pad = width - n, left = how == '<' ? 0 : how == '>' ? pad : pad / 2 + (pad & width & 1);
    return tt_pad_around(tt_copy_str(s), fill->ptr, fill->len, 0, left, pad, line);
}

static tt_str tt_zero_fill(tt_str *s, int64_t n, int64_t width, int line) {
    if (n >= width) return tt_copy_str(s);
    int64_t k = s->len && (s->ptr[0] == '+' || s->ptr[0] == '-');
    return tt_pad_around(tt_copy_str(s), "0", 1, k, width - n, width - n, line);
}

static tt_str tt_str_zfill(tt_str *s, int64_t width, int line) { return tt_zero_fill(s, tt_str_len(s), width, line); }

static void tt_print_str(tt_str *s) { tt_out_put(s->ptr, (size_t)s->len); }

__attribute__((noinline)) static void tt_print_int(int64_t x) {
    char buf[24];
    tt_str text = tt_int_text(buf, x);
    tt_print_str(&text);
}

__attribute__((noinline)) static void tt_print_float(double x) {
    char buf[64];
    tt_str text = tt_float_text(buf, x);
    tt_print_str(&text);
}

__attribute__((noinline)) static void tt_print_bool(bool x) {
    tt_str text = tt_bool_text(x);
    tt_print_str(&text);
}
