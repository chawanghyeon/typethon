#define TT_DEC_MODULUS 2305843009213693951ULL
#define TT_DEC_LIMIT 999999999999999999LL
#define TT_DEC_LOWEST (-2 * TT_DEC_LIMIT + 1)
#define TT_DEC_FAR (4 * TT_DEC_LIMIT)

static int64_t tt_dec_ndigits(const tt_Decimal *d) {
    if (d->n == 0) return 1;
    return tt_limb_digits(tt_dec_limbs(d), d->n);
}

static void tt_dec_digits(const tt_Decimal *d, char *out) {
    if (d->n == 0) {
        out[0] = '0';
        return;
    }
    const uint32_t *src = tt_dec_limbs(d);
    int64_t at = 0, lead = tt_dec_ndigits(d) - (int64_t)(d->n - 1) * 9;
    for (int32_t i = d->n - 1; i >= 0; i--) {
        int64_t width = i == d->n - 1 ? lead : 9;
        uint32_t v = src[i];
        for (int64_t j = width - 1; j >= 0; j--, v /= 10) out[at + j] = (char)('0' + v % 10);
        at += width;
    }
}

static char *tt_dec_digit_text(const tt_Decimal *d, int64_t n) {
    char *digits = tt_alloc((size_t)tt_size(0, n, 1));
    tt_dec_digits(d, digits);
    return digits;
}

static void tt_dec_zeros(tt_text *t, int64_t n) {
    for (; n > 0; n--) tt_text_put(t, "0", 1);
}

static void tt_dec_exponent(tt_text *t, char mark, int64_t e) {
    char buf[32];
    int n = snprintf(buf, sizeof buf, "%c%+lld", mark, (long long)e);
    tt_text_put(t, buf, (size_t)n);
}

static void tt_dec_name(tt_text *t, const tt_Decimal *d) {
    if (d->kind == TT_DEC_INF) {
        tt_text_put(t, "Infinity", 8);
        return;
    }
    if (d->kind == TT_DEC_SNAN) tt_text_put(t, "s", 1);
    tt_text_put(t, "NaN", 3);
    if (d->n == 0) return;
    int64_t nd = tt_dec_ndigits(d);
    char *dg = tt_dec_digit_text(d, nd);
    tt_text_put(t, dg, (size_t)nd);
    tt_free(dg);
}

static tt_str tt_dec_text(const tt_Decimal *d, bool sign) {
    tt_text t = {0};
    if (sign && d->sign) tt_text_put(&t, "-", 1);
    if (d->kind != TT_DEC_FINITE) {
        tt_dec_name(&t, d);
        return tt_text_str(&t);
    }
    int64_t nd = tt_dec_ndigits(d);
    char *dg = tt_dec_digit_text(d, nd);
    int64_t left = d->exp + nd, dot = d->exp <= 0 && left > -6 ? left : 1;
    if (dot <= 0) {
        tt_text_put(&t, "0.", 2);
        tt_dec_zeros(&t, -dot);
        tt_text_put(&t, dg, (size_t)nd);
    } else if (dot >= nd) {
        tt_text_put(&t, dg, (size_t)nd);
        tt_dec_zeros(&t, dot - nd);
    } else {
        tt_text_put(&t, dg, (size_t)dot);
        tt_text_put(&t, ".", 1);
        tt_text_put(&t, dg + dot, (size_t)(nd - dot));
    }
    if (left != dot) tt_dec_exponent(&t, 'E', left - dot);
    tt_free(dg);
    return tt_text_str(&t);
}

static tt_str tt_dec_str(const tt_Decimal *d) { return tt_dec_text(d, true); }

static void tt_print_Decimal(tt_Decimal *d) {
    tt_str s = tt_dec_text(d, true);
    tt_print_str(&s);
    tt_drop_str(&s);
}

static void tt_repr_Decimal(tt_Decimal *d) {
    tt_out_text("Decimal('");
    tt_print_Decimal(d);
    tt_out_text("')");
}

static tt_str tt_dec_repr(const tt_Decimal *d) {
    tt_text t = {0};
    tt_text *was = tt_capture(&t);
    tt_repr_Decimal((tt_Decimal *)d);
    tt_capture(was);
    return tt_text_str(&t);
}

static void tt_key_error_Decimal(tt_Decimal *k, int line) {
    if (tt_unwinding) return;
    tt_text t = {0};
    tt_text *was = tt_capture(&t);
    tt_repr_Decimal(k);
    tt_raise_shown_key(&t, was, line);
    TT_GIVE_KEY(tt_key_error_Decimal, k);
}

static bool tt_dec_word(const char *p, int64_t n, const char *word) {
    int64_t k = (int64_t)strlen(word);
    if (n != k) return false;
    for (int64_t i = 0; i < n; i++)
        if (tt_tolower((unsigned char)p[i]) != word[i]) return false;
    return true;
}

static bool tt_dec_scan_exp(const char *w, int64_t k, int64_t at, int64_t *exp) {
    int64_t sign = 1, v = 0;
    if (at < k && (w[at] == '+' || w[at] == '-')) sign = w[at++] == '-' ? -1 : 1;
    if (at >= k) return false;
    for (; at < k; at++) {
        if (w[at] < '0' || w[at] > '9') return false;
        v = v > TT_DEC_LIMIT / 4 ? TT_DEC_FAR : v * 10 + (w[at] - '0');
    }
    *exp = sign * v;
    return true;
}

static bool tt_dec_scan(tt_dw *x, const char *w, int64_t k, char *dg) {
    int64_t at = 0, nd = 0, frac = 0, exp = 0;
    bool point = false, any = false;
    for (; at < k; at++) {
        if (w[at] == '.' && !point) {
            point = true;
        } else if (w[at] >= '0' && w[at] <= '9') {
            dg[nd++] = w[at];
            frac += point;
            any = true;
        } else {
            break;
        }
    }
    if (!any) return false;
    if (at < k && (w[at] == 'e' || w[at] == 'E') && !tt_dec_scan_exp(w, k, at + 1, &exp)) return false;
    if (at < k && w[at] != 'e' && w[at] != 'E') return false;
    tt_bn_from_digits(&x->c, dg, nd);
    x->exp = exp - frac;
    return true;
}

static bool tt_dec_scan_special(tt_dw *x, const char *w, int64_t k, char *dg) {
    if (tt_dec_word(w, k, "inf") || tt_dec_word(w, k, "infinity")) {
        x->kind = TT_DEC_INF;
        return true;
    }
    bool quiet = k >= 3 && tt_dec_word(w, 3, "nan"), loud = k >= 4 && tt_dec_word(w, 4, "snan");
    if (!quiet && !loud) return false;
    int64_t at = loud ? 4 : 3, nd = 0;
    for (; at < k; at++) {
        if (!tt_isdigit((unsigned char)w[at])) return false;
        dg[nd++] = w[at];
    }
    x->kind = loud ? TT_DEC_SNAN : TT_DEC_NAN;
    tt_bn_from_digits(&x->c, dg, nd);
    return true;
}

static tt_str tt_as_ascii(tt_str *s);

static tt_Decimal tt_dec_from_ascii(tt_str *s, int line) {
    const char *p = s->ptr, *e = s->ptr + s->len;
    while (p < e && tt_is_space((unsigned char)*p)) p++;
    while (e > p && tt_is_space((unsigned char)e[-1])) e--;
    char *w = tt_alloc((size_t)tt_size(0, e - p, 2));
    char *dg = w + (e - p);
    int64_t k = 0;
    for (; p < e; p++)
        if (*p != '_') w[k++] = *p;
    tt_dw x;
    tt_dw_init(&x);
    int64_t at = 0;
    if (k > 0 && (w[0] == '+' || w[0] == '-')) x.sign = w[at++] == '-';
    bool ok = tt_dec_scan(&x, w + at, k - at, dg) || tt_dec_scan_special(&x, w + at, k - at, dg);
    tt_free(w);
    bool far = ok && x.kind == TT_DEC_FINITE && (x.exp < TT_DEC_LOWEST || tt_dw_adjusted(&x) > TT_DEC_LIMIT);
    if (!ok || far) {
        tt_dw_free(&x);
        if (far) tt_dec_signal(TT_INVALID_OPERATION, "InvalidOperation", line);
        else tt_dec_syntax(line);
        return (tt_Decimal){0};
    }
    return tt_dw_take(&x);
}

static tt_Decimal tt_dec_from_str(tt_str *s, int line) {
    if (s->chars == s->len) return tt_dec_from_ascii(s, line);
    tt_str plain = tt_as_ascii(s);
    tt_Decimal d = tt_dec_from_ascii(&plain, line);
    tt_drop_str(&plain);
    return d;
}

static tt_Decimal tt_dec_from_float(double v) {
    tt_Decimal r = {0};
    if (isnan(v)) return tt_dec_special(0, TT_DEC_NAN);
    if (isinf(v)) return tt_dec_special(v < 0, TT_DEC_INF);
    int e;
    double m = frexp(fabs(v), &e);
    uint64_t mant = (uint64_t)ldexp(m, 53);
    e -= 53;
    r.sign = signbit(v) != 0;
    if (mant == 0) return r;
    for (; e < 0 && !(mant & 1); e++) mant >>= 1;
    tt_dw w;
    tt_dw_init(&w);
    w.sign = r.sign;
    tt_bn_set(&w.c, mant);
    for (; e > 0; e -= e > 29 ? 29 : e) tt_bn_mul_add(&w.c, 1u << (e > 29 ? 29 : e), 0);
    for (int k = -e; k > 0; k -= k > 13 ? 13 : k) {
        uint32_t f = 1;
        for (int j = 0; j < (k > 13 ? 13 : k); j++) f *= 5;
        tt_bn_mul_add(&w.c, f, 0);
    }
    w.exp = e < 0 ? e : 0;
    return tt_dw_take(&w);
}

static int64_t tt_dec_to_int(const tt_Decimal *d, int line) {
    if (d->kind == TT_DEC_INF) {
        tt_raise(TT_OVERFLOW_ERROR, "cannot convert Infinity to integer", line);
        return 0;
    }
    if (d->kind != TT_DEC_FINITE) {
        tt_raise(TT_VALUE_ERROR, "cannot convert NaN to integer", line);
        return 0;
    }
    tt_dw w;
    tt_dw_init(&w);
    tt_dw_load(&w, d);
    if (w.exp < 0) tt_bn_chop(&w.c, -w.exp);
    else if (w.exp > 0 && w.c.n && w.exp < 40) tt_bn_shl(&w.c, w.exp, line);
    bool big = w.c.n > 3 || (w.c.n && w.exp >= 40);
    uint64_t v = 0;
    for (int32_t i = w.c.n - 1; i >= 0 && !big; i--) {
        big = v > (UINT64_MAX - w.c.d[i]) / TT_BN_BASE;
        v = v * TT_BN_BASE + w.c.d[i];
    }
    uint64_t limit = w.sign ? (uint64_t)INT64_MAX + 1 : (uint64_t)INT64_MAX;
    tt_dw_free(&w);
    if (big || v > limit) {
        tt_too_big(line);
        return 0;
    }
    return w.sign ? (int64_t)(0 - v) : (int64_t)v;
}

static double tt_dec_to_float(const tt_Decimal *d, int line) {
    if (d->kind == TT_DEC_SNAN) {
        tt_raise(TT_VALUE_ERROR, "cannot convert signaling NaN to float", line);
        return 0.0;
    }
    if (d->kind == TT_DEC_NAN) return d->sign ? -NAN : NAN;
    tt_str s = tt_dec_text(d, true);
    char *tmp = tt_alloc((size_t)tt_size(s.len, 1, 1));
    memcpy(tmp, s.ptr, (size_t)s.len);
    tmp[s.len] = 0;
    double v = strtod(tmp, NULL);
    tt_free(tmp);
    tt_drop_str(&s);
    return v;
}

static int64_t tt_dec_round_to_int(const tt_Decimal *d, int line) {
    if (d->kind == TT_DEC_INF) {
        tt_raise(TT_OVERFLOW_ERROR, "cannot round an infinity", line);
        return 0;
    }
    if (d->kind != TT_DEC_FINITE) {
        tt_raise(TT_VALUE_ERROR, "cannot round a NaN", line);
        return 0;
    }
    tt_Decimal r = tt_dec_integral(d, TT_DEC_HALF_EVEN, line);
    int64_t v = tt_dec_to_int(&r, line);
    tt_drop_Decimal(&r);
    return v;
}

static tt_Decimal tt_dec_round(const tt_Decimal *d, int64_t n, int line) {
    tt_Decimal one = tt_dec_from_int(1);
    one.exp = n > TT_DEC_LIMIT ? -TT_DEC_LIMIT : n < -TT_DEC_LIMIT ? TT_DEC_LIMIT : -n;
    return tt_dec_quantize(d, &one, TT_DEC_MODE, line);
}

static bool tt_truth_Decimal(const tt_Decimal *d) { return d->kind != TT_DEC_FINITE || d->n != 0; }

static void tt_bn_load(tt_bn *b, const tt_Decimal *d) {
    tt_bn_reserve(b, d->n);
    memcpy(b->d, tt_dec_limbs(d), sizeof(uint32_t) * (size_t)d->n);
    b->n = d->n;
}

static int tt_dec_order(const tt_Decimal *a, const tt_Decimal *b) {
    int ai = a->kind == TT_DEC_INF ? (a->sign ? -1 : 1) : 0, bi = b->kind == TT_DEC_INF ? (b->sign ? -1 : 1) : 0;
    if (ai || bi) return ai == bi ? 0 : ai < bi ? -1 : 1;
    if (a->n == 0 || b->n == 0) return a->n == b->n ? 0 : a->n == 0 ? (b->sign ? 1 : -1) : (a->sign ? -1 : 1);
    if (a->sign != b->sign) return a->sign ? -1 : 1;
    int s = a->sign ? -1 : 1;
    int64_t aa = a->exp + tt_dec_ndigits(a), bb = b->exp + tt_dec_ndigits(b);
    if (aa != bb) return aa > bb ? s : -s;
    tt_bn x, y;
    tt_bn_init(&x);
    tt_bn_init(&y);
    tt_bn_load(&x, a);
    tt_bn_load(&y, b);
    if (a->exp > b->exp) tt_bn_shl(&x, a->exp - b->exp, 0);
    else tt_bn_shl(&y, b->exp - a->exp, 0);
    int c = tt_bn_cmp(&x, &y);
    tt_bn_free(&x);
    tt_bn_free(&y);
    return s * c;
}

static bool tt_dec_unordered(const tt_Decimal *a, const tt_Decimal *b, bool signals) {
    bool loud = a->kind == TT_DEC_SNAN || b->kind == TT_DEC_SNAN;
    bool quiet = a->kind == TT_DEC_NAN || b->kind == TT_DEC_NAN;
    if (loud || (quiet && signals)) tt_dec_invalid(0);
    return loud || quiet;
}

static bool tt_eq_Decimal(tt_Decimal *a, tt_Decimal *b) {
    return !tt_dec_unordered(a, b, false) && tt_dec_order(a, b) == 0;
}

static bool tt_cmp_Decimal(tt_Decimal *a, tt_Decimal *b, tt_op op) {
    return !tt_dec_unordered(a, b, true) && tt_order(tt_dec_order(a, b), op);
}

static bool tt_lt_Decimal(tt_Decimal *a, tt_Decimal *b) { return tt_cmp_Decimal(a, b, TT_LT); }

static bool tt_dec_cmp_int(const tt_Decimal *a, int64_t v, tt_op op) {
    tt_Decimal b[1] = {tt_dec_from_int(v)};
    return tt_cmp_Decimal((tt_Decimal *)a, b, op);
}

static bool tt_eq_Decimal_int(const tt_Decimal *a, int64_t v) {
    tt_Decimal b[1] = {tt_dec_from_int(v)};
    return tt_eq_Decimal((tt_Decimal *)a, b);
}

static bool tt_dec_cmp_float(const tt_Decimal *a, double v, tt_op op) {
    tt_Decimal b = tt_dec_from_float(v);
    bool r = tt_cmp_Decimal((tt_Decimal *)a, &b, op);
    tt_drop_Decimal(&b);
    return r;
}

static bool tt_eq_Decimal_float(const tt_Decimal *a, double v) {
    tt_Decimal b = tt_dec_from_float(v);
    bool r = tt_eq_Decimal((tt_Decimal *)a, &b);
    tt_drop_Decimal(&b);
    return r;
}

static tt_Decimal tt_min_Decimal(tt_Decimal *a, tt_Decimal *b) { return tt_copy_Decimal(tt_lt_Decimal(b, a) ? b : a); }
static tt_Decimal tt_max_Decimal(tt_Decimal *a, tt_Decimal *b) { return tt_copy_Decimal(tt_lt_Decimal(a, b) ? b : a); }

static uint64_t tt_dec_mulmod(uint64_t a, uint64_t b) { return (uint64_t)((__uint128_t)a * b % TT_DEC_MODULUS); }

static uint64_t tt_dec_powmod(uint64_t base, uint64_t e) {
    uint64_t r = 1;
    for (; e; e >>= 1, base = tt_dec_mulmod(base, base))
        if (e & 1) r = tt_dec_mulmod(r, base);
    return r;
}

static int64_t tt_pyhash_Decimal(tt_Decimal *d) {
    if (d->kind == TT_DEC_INF) return d->sign ? -314159 : 314159;
    if (d->kind != TT_DEC_FINITE) {
        if (d->kind == TT_DEC_SNAN) tt_raise(TT_TYPE_ERROR, "Cannot hash a signaling NaN value.", 0);
        return 0;
    }
    const uint32_t *src = tt_dec_limbs(d);
    uint64_t h = 0;
    for (int32_t i = d->n - 1; i >= 0; i--) h = (uint64_t)(((__uint128_t)h * TT_BN_BASE + src[i]) % TT_DEC_MODULUS);
    uint64_t inverse = (uint64_t)(((__uint128_t)TT_DEC_MODULUS * 9 + 1) / 10);
    uint64_t scale = d->exp >= 0 ? tt_dec_powmod(10, (uint64_t)d->exp) : tt_dec_powmod(inverse, (uint64_t)-d->exp);
    h = tt_dec_mulmod(h, scale);
    int64_t r = d->sign ? -(int64_t)h : (int64_t)h;
    return r == -1 ? -2 : r;
}

static uint64_t tt_hash_Decimal(tt_Decimal *d) { return tt_mix((uint64_t)tt_pyhash_Decimal(d)); }

static void tt_dec_round_places(tt_dw *w, int64_t places, int line) {
    if (w->c.n == 0) return;
    int64_t adjusted = tt_dw_adjusted(w);
    tt_dw_rescale(w, adjusted + 1 - places, TT_DEC_MODE, line);
    if (tt_dw_adjusted(w) != adjusted) tt_dw_rescale(w, tt_dw_adjusted(w) + 1 - places, TT_DEC_MODE, line);
}

static bool tt_dec_places(tt_dw *w, int64_t prec, int line) {
    if (w->c.n == 0 || tt_dw_adjusted(w) < TT_DEC_LIMIT - prec) return tt_dw_rescale(w, -prec, TT_DEC_MODE, line);
    tt_raise(TT_VALUE_ERROR, "format specification exceeds internal limits of _decimal", line);
    return false;
}

static void tt_dec_layout(tt_text *t, const tt_dw *w, char type, int64_t prec, char sign, bool alt) {
    tt_Decimal d = {0};
    d.n = w->c.n;
    d.limbs = w->c.d;
    int64_t nd = tt_bn_digits(&w->c);
    char *dg = tt_dec_digit_text(&d, nd);
    int64_t left = w->exp + nd, dot = 1;
    if (type == 'e' || type == 'E') dot = w->c.n == 0 && prec >= 0 ? 1 - prec : 1;
    else if (strchr("fF%", type) || (w->exp <= 0 && left > -6)) dot = left;
    if (w->sign) tt_text_put(t, "-", 1);
    else if (sign == '+' || sign == ' ') tt_text_put(t, &sign, 1);
    int64_t zeros = dot < 0 ? -dot : 0, rest = dot < 0 ? nd : dot <= nd ? nd - dot : 0;
    const char *tail = dot < 0 ? dg : dg + (dot <= nd ? dot : nd);
    if (dot < 0 || dot == 0) tt_text_put(t, "0", 1);
    else tt_text_put(t, dg, (size_t)(dot < nd ? dot : nd));
    if (dot > nd) tt_dec_zeros(t, dot - nd);
    if (zeros + rest > 0 || alt) tt_text_put(t, ".", 1);
    tt_dec_zeros(t, zeros);
    tt_text_put(t, tail, (size_t)rest);
    if (left != dot || type == 'e' || type == 'E') tt_dec_exponent(t, type == 'E' || type == 'G' ? 'E' : 'e', left - dot);
    if (type == '%') tt_text_put(t, "%", 1);
    tt_free(dg);
}

static tt_str tt_dec_fmt(const tt_Decimal *d, char type, int64_t prec, char sign, bool alt, int64_t zeros, int line) {
    tt_text t = {0};
    if (d->kind != TT_DEC_FINITE) {
        if (d->sign) tt_text_put(&t, "-", 1);
        else if (sign == '+' || sign == ' ') tt_text_put(&t, &sign, 1);
        tt_dec_name(&t, d);
        if (type == '%') tt_text_put(&t, "%", 1);
        tt_str shown = tt_text_str(&t);
        return tt_fmt_pad(shown, " ", 1, '>', zeros, line);
    }
    tt_dw w;
    tt_dw_init(&w);
    tt_dw_load(&w, d);
    if (!type) type = 'G';
    if (type == '%') w.exp += 2;
    bool whole = strchr("fF%", type) != NULL, fits = true;
    if (prec >= 0 && (type == 'e' || type == 'E')) tt_dec_round_places(&w, prec + 1, line);
    else if (prec >= 0 && whole) fits = tt_dec_places(&w, prec, line);
    else if (prec >= 0 && tt_bn_digits(&w.c) > prec) tt_dec_round_places(&w, prec > 0 ? prec : 1, line);
    if (w.c.n == 0 && w.exp > 0 && whole) w.exp = 0;
    if (fits && whole && (w.exp > INT32_MAX || w.exp < -INT32_MAX)) fits = tt_no_memory(line);
    if (fits) tt_dec_layout(&t, &w, type, prec, sign, alt);
    tt_dw_free(&w);
    return tt_text_str(&t);
}

static void tt_sum_step_Decimal(tt_Decimal *acc, tt_Decimal *x, int line) {
    tt_Decimal t = tt_add_Decimal(acc, x, line);
    tt_drop_Decimal(acc);
    *acc = t;
}

static void tt_dec_shape(const tt_Decimal *d, int64_t *digits, int64_t *places) {
    tt_Decimal n = tt_dec_normalize(d, 0);
    int64_t len = tt_dec_ndigits(&n);
    *places = n.exp < 0 ? -(int64_t)n.exp : 0;
    *digits = n.exp >= 0 ? len + n.exp : (len > *places ? len : *places);
    tt_drop_Decimal(&n);
}

static int64_t tt_dec_digit_count(const tt_Decimal *d) {
    int64_t digits, places;
    tt_dec_shape(d, &digits, &places);
    return digits;
}

static int64_t tt_dec_place_count(const tt_Decimal *d) {
    int64_t digits, places;
    tt_dec_shape(d, &digits, &places);
    return places;
}
