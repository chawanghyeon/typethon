#define TT_BN_BASE 1000000000u
#define TT_BN_INLINE 24
#define TT_DEC_EMAX 999999
#define TT_DEC_PREC (tt_dec_now ? tt_dec_now->prec : TT_DEC_PLACES)
#define TT_DEC_MODE (tt_dec_now ? tt_dec_now->mode : 0)
#define TT_DEC_PLACES 28
#define TT_DEC_ETINY (1 - TT_DEC_EMAX - TT_DEC_PREC)

typedef struct {
    _Atomic int64_t refs;
    int64_t prec;
    int mode;
} tt_dec_setting;

static TT_THREAD tt_dec_setting *tt_dec_now;

typedef struct {
    uint32_t *d;
    int32_t n, cap;
    uint32_t inl[TT_BN_INLINE];
} tt_bn;

static const uint32_t tt_dec_p10[10] = {
    1u, 10u, 100u, 1000u, 10000u, 100000u, 1000000u, 10000000u, 100000000u, 1000000000u,
};

static void tt_bn_init(tt_bn *b) {
    b->d = b->inl;
    b->n = 0;
    b->cap = TT_BN_INLINE;
}

static void tt_bn_free(tt_bn *b) {
    if (b->d != b->inl) tt_free(b->d);
    b->d = b->inl;
}

static void tt_bn_reserve(tt_bn *b, int32_t need) {
    if (need <= b->cap) return;
    int32_t cap = (int32_t)tt_grown(b->cap, need, TT_BN_INLINE);
    uint32_t *p = tt_alloc((size_t)tt_size(0, cap, sizeof(uint32_t)));
    memcpy(p, b->d, sizeof(uint32_t) * (size_t)b->n);
    if (b->d != b->inl) tt_free(b->d);
    b->d = p;
    b->cap = cap;
}

static void tt_bn_trim(tt_bn *b) {
    while (b->n > 0 && b->d[b->n - 1] == 0) b->n--;
}

static void tt_bn_set(tt_bn *b, uint64_t v) {
    b->n = 0;
    tt_bn_reserve(b, 3);
    for (; v; v /= TT_BN_BASE) b->d[b->n++] = (uint32_t)(v % TT_BN_BASE);
}

static void tt_bn_assign(tt_bn *dst, const tt_bn *src) {
    tt_bn_reserve(dst, src->n);
    memcpy(dst->d, src->d, sizeof(uint32_t) * (size_t)src->n);
    dst->n = src->n;
}

static int tt_bn_cmp(const tt_bn *a, const tt_bn *b) {
    if (a->n != b->n) return a->n > b->n ? 1 : -1;
    for (int32_t i = a->n - 1; i >= 0; i--)
        if (a->d[i] != b->d[i]) return a->d[i] > b->d[i] ? 1 : -1;
    return 0;
}

static void tt_bn_add(tt_bn *a, const tt_bn *b) {
    int32_t n = a->n > b->n ? a->n : b->n;
    tt_bn_reserve(a, n + 1);
    for (int32_t i = a->n; i < n; i++) a->d[i] = 0;
    uint32_t carry = 0;
    for (int32_t i = 0; i < n; i++) {
        uint32_t s = a->d[i] + (i < b->n ? b->d[i] : 0u) + carry;
        carry = s >= TT_BN_BASE;
        a->d[i] = carry ? s - TT_BN_BASE : s;
    }
    a->n = n;
    if (carry) a->d[a->n++] = 1;
}

static void tt_bn_sub(tt_bn *a, const tt_bn *b) {
    int64_t borrow = 0;
    for (int32_t i = 0; i < a->n; i++) {
        int64_t s = (int64_t)a->d[i] - (i < b->n ? (int64_t)b->d[i] : 0) - borrow;
        borrow = s < 0;
        a->d[i] = (uint32_t)(borrow ? s + TT_BN_BASE : s);
    }
    tt_bn_trim(a);
}

static void tt_bn_mul_add(tt_bn *b, uint32_t m, uint32_t add) {
    uint64_t carry = add;
    for (int32_t i = 0; i < b->n; i++) {
        uint64_t t = (uint64_t)b->d[i] * m + carry;
        b->d[i] = (uint32_t)(t % TT_BN_BASE);
        carry = t / TT_BN_BASE;
    }
    if (carry) {
        tt_bn_reserve(b, b->n + 1);
        b->d[b->n++] = (uint32_t)carry;
    }
}

static uint32_t tt_bn_div_small(tt_bn *b, uint32_t m) {
    uint64_t rem = 0;
    for (int32_t i = b->n - 1; i >= 0; i--) {
        uint64_t t = rem * TT_BN_BASE + b->d[i];
        b->d[i] = (uint32_t)(t / m);
        rem = t % m;
    }
    tt_bn_trim(b);
    return (uint32_t)rem;
}

static void tt_bn_mul(tt_bn *r, const tt_bn *a, const tt_bn *b) {
    r->n = 0;
    if (a->n == 0 || b->n == 0) return;
    int32_t n = a->n + b->n;
    tt_bn_reserve(r, n);
    memset(r->d, 0, sizeof(uint32_t) * (size_t)n);
    for (int32_t i = 0; i < a->n; i++) {
        uint64_t carry = 0;
        for (int32_t j = 0; j < b->n; j++) {
            uint64_t t = (uint64_t)a->d[i] * b->d[j] + r->d[i + j] + carry;
            r->d[i + j] = (uint32_t)(t % TT_BN_BASE);
            carry = t / TT_BN_BASE;
        }
        r->d[i + b->n] = (uint32_t)carry;
    }
    r->n = n;
    tt_bn_trim(r);
}

static bool tt_bn_shl(tt_bn *b, int64_t k, int line) {
    if (b->n == 0 || k <= 0) return true;
    if (k > INT32_MAX) return tt_no_memory(line);
    int32_t limbs = (int32_t)(k / 9);
    tt_bn_reserve(b, b->n + limbs + 1);
    if (limbs) {
        memmove(b->d + limbs, b->d, sizeof(uint32_t) * (size_t)b->n);
        memset(b->d, 0, sizeof(uint32_t) * (size_t)limbs);
        b->n += limbs;
    }
    if (k % 9) tt_bn_mul_add(b, tt_dec_p10[k % 9], 0);
    return true;
}

static int tt_bn_digit(const tt_bn *b, int64_t i) {
    int64_t limb = i / 9;
    if (limb >= b->n) return 0;
    return (int)((b->d[limb] / tt_dec_p10[i % 9]) % 10);
}

static bool tt_bn_low_zero(const tt_bn *b, int64_t k) {
    int64_t whole = k / 9;
    for (int64_t i = 0; i < whole && i < b->n; i++)
        if (b->d[i]) return false;
    if (k % 9 && whole < b->n) return b->d[whole] % tt_dec_p10[k % 9] == 0;
    return true;
}

static int tt_bn_chop(tt_bn *b, int64_t k) {
    if (k <= 0) return 0;
    int top = tt_bn_digit(b, k - 1);
    bool below = tt_bn_low_zero(b, k - 1);
    int rest = top == 0 && below ? 0 : top < 5 ? 1 : top == 5 && below ? 2 : 3;
    int64_t limbs = k / 9;
    if (limbs >= b->n) {
        b->n = 0;
    } else if (limbs) {
        memmove(b->d, b->d + limbs, sizeof(uint32_t) * (size_t)(b->n - limbs));
        b->n -= (int32_t)limbs;
    }
    if (k % 9) tt_bn_div_small(b, tt_dec_p10[k % 9]);
    return rest;
}

static int64_t tt_limb_digits(const uint32_t *limbs, int64_t n) {
    int k = 1;
    while (k < 9 && limbs[n - 1] >= tt_dec_p10[k]) k++;
    return (n - 1) * 9 + k;
}

static int64_t tt_bn_digits(const tt_bn *b) {
    if (b->n == 0) return 1;
    return tt_limb_digits(b->d, b->n);
}

static void tt_bn_from_digits(tt_bn *b, const char *d, int64_t n) {
    int64_t lead = 0;
    while (lead < n && d[lead] == '0') lead++;
    d += lead;
    n -= lead;
    int32_t limbs = (int32_t)((n + 8) / 9);
    tt_bn_reserve(b, limbs);
    for (int32_t k = 0; k < limbs; k++) {
        int64_t hi = n - (int64_t)k * 9, lo = hi > 9 ? hi - 9 : 0;
        uint32_t v = 0;
        for (int64_t j = lo; j < hi; j++) v = v * 10 + (uint32_t)(d[j] - '0');
        b->d[k] = v;
    }
    b->n = limbs;
}

static void tt_bn_divmod(tt_bn *q, tt_bn *r, const tt_bn *a, const tt_bn *b) {
    q->n = 0;
    if (tt_bn_cmp(a, b) < 0) {
        tt_bn_assign(r, a);
        return;
    }
    if (b->n == 1) {
        tt_bn_assign(q, a);
        tt_bn_set(r, tt_bn_div_small(q, b->d[0]));
        return;
    }
    uint32_t f = (uint32_t)(TT_BN_BASE / ((uint64_t)b->d[b->n - 1] + 1));
    tt_bn u, v;
    tt_bn_init(&u);
    tt_bn_init(&v);
    tt_bn_assign(&u, a);
    tt_bn_assign(&v, b);
    tt_bn_mul_add(&u, f, 0);
    tt_bn_mul_add(&v, f, 0);
    tt_bn_reserve(&u, a->n + 1);
    while (u.n < a->n + 1) u.d[u.n++] = 0;
    int32_t n = v.n, m = a->n - n;
    tt_bn_reserve(q, m + 1);
    for (int32_t j = m; j >= 0; j--) {
        uint64_t num = (uint64_t)u.d[j + n] * TT_BN_BASE + u.d[j + n - 1];
        uint64_t qhat = num / v.d[n - 1], rhat = num % v.d[n - 1];
        while (qhat >= TT_BN_BASE || qhat * v.d[n - 2] > rhat * TT_BN_BASE + u.d[j + n - 2]) {
            qhat--;
            rhat += v.d[n - 1];
            if (rhat >= TT_BN_BASE) break;
        }
        int64_t borrow = 0;
        uint64_t carry = 0;
        for (int32_t i = 0; i < n; i++) {
            uint64_t p = qhat * v.d[i] + carry;
            carry = p / TT_BN_BASE;
            int64_t s = (int64_t)u.d[i + j] - (int64_t)(p % TT_BN_BASE) - borrow;
            borrow = s < 0;
            u.d[i + j] = (uint32_t)(borrow ? s + TT_BN_BASE : s);
        }
        int64_t top = (int64_t)u.d[j + n] - (int64_t)carry - borrow;
        borrow = top < 0;
        u.d[j + n] = (uint32_t)(borrow ? top + TT_BN_BASE : top);
        if (borrow) {
            qhat--;
            uint32_t c = 0;
            for (int32_t i = 0; i < n; i++) {
                uint32_t s = u.d[i + j] + v.d[i] + c;
                c = s >= TT_BN_BASE;
                u.d[i + j] = c ? s - TT_BN_BASE : s;
            }
            u.d[j + n] = (u.d[j + n] + c) % TT_BN_BASE;
        }
        q->d[j] = (uint32_t)qhat;
    }
    q->n = m + 1;
    tt_bn_trim(q);
    tt_bn_reserve(r, n);
    memcpy(r->d, u.d, sizeof(uint32_t) * (size_t)n);
    r->n = n;
    tt_bn_trim(r);
    tt_bn_div_small(r, f);
    tt_bn_free(&u);
    tt_bn_free(&v);
}

typedef enum { TT_DEC_FINITE, TT_DEC_INF, TT_DEC_NAN, TT_DEC_SNAN } tt_dec_kind;
typedef enum {
    TT_DEC_HALF_EVEN,
    TT_DEC_HALF_UP,
    TT_DEC_HALF_DOWN,
    TT_DEC_DOWN,
    TT_DEC_UP,
    TT_DEC_CEILING,
    TT_DEC_FLOOR,
    TT_DEC_05UP,
} tt_dec_mode;

typedef struct {
    uint32_t w[4];
    uint32_t *limbs;
    int32_t n;
    uint8_t sign, kind;
    int64_t exp;
} tt_Decimal;

typedef struct {
    int sign, kind;
    int64_t exp;
    tt_bn c;
} tt_dw;

static void tt_dw_init(tt_dw *w) {
    w->sign = 0;
    w->kind = TT_DEC_FINITE;
    w->exp = 0;
    tt_bn_init(&w->c);
}

static void tt_dw_free(tt_dw *w) { tt_bn_free(&w->c); }

static const uint32_t *tt_dec_limbs(const tt_Decimal *d) { return d->limbs ? d->limbs : d->w; }

static void tt_dw_load(tt_dw *w, const tt_Decimal *d) {
    const uint32_t *src = tt_dec_limbs(d);
    w->sign = d->sign;
    w->kind = d->kind;
    w->exp = d->exp;
    tt_bn_reserve(&w->c, d->n);
    memcpy(w->c.d, src, sizeof(uint32_t) * (size_t)d->n);
    w->c.n = d->n;
}

static tt_Decimal tt_dw_take(tt_dw *w) {
    tt_Decimal r = {0};
    r.sign = (uint8_t)w->sign;
    r.kind = (uint8_t)w->kind;
    r.exp = w->exp;
    r.n = w->c.n;
    if (w->c.n > 4) {
        r.limbs = tt_alloc((size_t)tt_size(0, w->c.n, sizeof(uint32_t)));
        memcpy(r.limbs, w->c.d, sizeof(uint32_t) * (size_t)w->c.n);
    } else if (w->c.n > 0) {
        memcpy(r.w, w->c.d, sizeof(uint32_t) * (size_t)w->c.n);
    }
    tt_dw_free(w);
    return r;
}

static void tt_drop_Decimal(tt_Decimal *d) {
    tt_free(d->limbs);
    d->limbs = NULL;
}

static tt_Decimal tt_copy_Decimal(tt_Decimal *d) {
    tt_Decimal r = *d;
    if (d->limbs) {
        r.limbs = tt_alloc((size_t)tt_size(0, d->n, sizeof(uint32_t)));
        memcpy(r.limbs, d->limbs, sizeof(uint32_t) * (size_t)d->n);
    }
    return r;
}

static bool tt_dec_is_zero(const tt_Decimal *d) { return d->kind == TT_DEC_FINITE && d->n == 0; }

static tt_Decimal tt_dec_from_int(int64_t v) {
    tt_Decimal r = {0};
    uint64_t u = tt_magnitude(v);
    r.sign = v < 0;
    for (; u; u /= TT_BN_BASE) r.w[r.n++] = (uint32_t)(u % TT_BN_BASE);
    return r;
}

static void tt_dec_signal(tt_error e, const char *what, int line) {
    if (tt_unwinding) return;
    char text[96];
    snprintf(text, sizeof text, "[<class 'decimal.%s'>]", what);
    tt_raise(e, text, line);
    tt_raised.key = TT_TUPLE_KEY;
    TT_GIVE("([N])", tt_py_attribute("decimal", what, true));
}

static void tt_dec_invalid(int line) { tt_dec_signal(TT_INVALID_OPERATION, "InvalidOperation", line); }
static void tt_dec_syntax(int line) { tt_dec_signal(TT_INVALID_OPERATION, "ConversionSyntax", line); }
static void tt_dec_undefined(int line) { tt_dec_signal(TT_INVALID_OPERATION, "DivisionUndefined", line); }
static void tt_dec_impossible(int line) { tt_dec_signal(TT_INVALID_OPERATION, "DivisionImpossible", line); }
static void tt_dec_by_zero(int line) { tt_dec_signal(TT_DIVISION_BY_ZERO, "DivisionByZero", line); }
static void tt_dec_overflow(int line) { tt_dec_signal(TT_OVERFLOW, "Overflow", line); }

static bool tt_dec_bump(int mode, int sign, int rest, uint32_t last) {
    if (rest == 0) return false;
    if (mode == TT_DEC_DOWN) return false;
    if (mode == TT_DEC_UP) return true;
    if (mode == TT_DEC_HALF_UP) return rest >= 2;
    if (mode == TT_DEC_HALF_DOWN) return rest == 3;
    if (mode == TT_DEC_HALF_EVEN) return rest == 3 || (rest == 2 && (last & 1u));
    if (mode == TT_DEC_CEILING) return !sign;
    if (mode == TT_DEC_FLOOR) return sign;
    return last % 5 == 0;
}

static uint32_t tt_bn_last_digit(const tt_bn *b) { return b->n ? b->d[0] % 10 : 0; }

static void tt_dw_cut(tt_dw *w, int64_t drop, int mode) {
    int rest = 1;
    if (drop <= tt_bn_digits(&w->c)) rest = tt_bn_chop(&w->c, drop);
    else w->c.n = 0;
    if (tt_dec_bump(mode, w->sign, rest, tt_bn_last_digit(&w->c))) tt_bn_mul_add(&w->c, 1, 1);
}

static bool tt_dw_round(tt_dw *w, int64_t prec, int mode) {
    int64_t tiny = 1 - TT_DEC_EMAX - prec, top = TT_DEC_EMAX + 1 - prec;
    if (w->kind != TT_DEC_FINITE) return true;
    if (w->c.n == 0) {
        w->exp = w->exp < tiny ? tiny : w->exp > TT_DEC_EMAX ? TT_DEC_EMAX : w->exp;
        return true;
    }
    int64_t exp_min = tt_bn_digits(&w->c) + w->exp - prec;
    if (exp_min > top) return false;
    if (exp_min < tiny) exp_min = tiny;
    if (w->exp >= exp_min) return true;
    tt_dw_cut(w, exp_min - w->exp, mode);
    w->exp = exp_min;
    if (tt_bn_digits(&w->c) > prec) {
        tt_bn_chop(&w->c, 1);
        w->exp++;
    }
    return w->exp <= top;
}

static bool tt_dw_fix(tt_dw *w, int line) {
    bool ok = tt_dw_round(w, TT_DEC_PREC, TT_DEC_MODE);
    if (!ok) tt_dec_overflow(line);
    return ok;
}

static bool tt_dw_rescale(tt_dw *w, int64_t exp, int mode, int line) {
    bool fits = true;
    if (w->kind != TT_DEC_FINITE) return fits;
    if (w->exp >= exp) fits = tt_bn_shl(&w->c, w->exp - exp, line);
    else if (w->c.n) tt_dw_cut(w, exp - w->exp, mode);
    w->exp = exp;
    return fits;
}

static tt_Decimal tt_dec_special(int sign, int kind) {
    tt_Decimal r = {0};
    r.sign = (uint8_t)sign;
    r.kind = (uint8_t)kind;
    return r;
}

static tt_Decimal tt_dec_finish(tt_dw *w, int line) {
    if (!tt_dw_fix(w, line)) {
        tt_dw_free(w);
        return (tt_Decimal){0};
    }
    return tt_dw_take(w);
}

static tt_Decimal tt_dec_done(tt_dw *w, bool fits, int line) {
    if (fits) return tt_dec_finish(w, line);
    tt_dw_free(w);
    return (tt_Decimal){0};
}

static tt_Decimal tt_dec_payload(const tt_Decimal *nan) {
    int64_t kept = TT_DEC_PREC, whole = kept / 9;
    tt_dw w;
    tt_dw_init(&w);
    tt_dw_load(&w, nan);
    if (tt_bn_digits(&w.c) > kept) {
        if (kept % 9) w.c.d[whole] %= tt_dec_p10[kept % 9];
        w.c.n = (int32_t)(whole + (kept % 9 != 0));
        tt_bn_trim(&w.c);
    }
    return tt_dw_take(&w);
}

static bool tt_nans(const tt_Decimal *a, const tt_Decimal *b, tt_Decimal *out, int line) {
    const tt_Decimal *pick = NULL;
    if (a->kind == TT_DEC_SNAN) pick = a;
    else if (b && b->kind == TT_DEC_SNAN) pick = b;
    else if (a->kind == TT_DEC_NAN) pick = a;
    else if (b && b->kind == TT_DEC_NAN) pick = b;
    if (!pick) return false;
    *out = (tt_Decimal){0};
    if (pick->kind == TT_DEC_SNAN) tt_dec_invalid(line);
    else *out = tt_dec_payload(pick);
    return true;
}

static bool tt_nan(const tt_Decimal *a, tt_Decimal *out, int line) { return tt_nans(a, NULL, out, line); }

static bool tt_dec_align(tt_dw *x, tt_dw *y, int64_t prec, int line) {
    tt_dw *tmp = x->exp < y->exp ? y : x, *other = tmp == x ? y : x;
    int64_t tmp_len = tt_bn_digits(&tmp->c), other_len = tt_bn_digits(&other->c);
    int64_t drop = tmp_len - prec - 2;
    int64_t exp = tmp->exp + (drop < -1 ? drop : -1);
    if (other_len + other->exp - 1 < exp) {
        tt_bn_set(&other->c, 1);
        other->exp = exp;
    }
    bool fits = tt_bn_shl(&tmp->c, tmp->exp - other->exp, line);
    tmp->exp = other->exp;
    return fits;
}

static tt_Decimal tt_dec_addsub(const tt_Decimal *a, const tt_Decimal *b, bool negate, int line) {
    tt_Decimal r = {0};
    int bsign = b->sign ^ negate;
    if (a->kind || b->kind) {
        if (tt_nans(a, b, &r, line)) return r;
        if (a->kind == TT_DEC_INF && b->kind == TT_DEC_INF && a->sign != bsign) {
            tt_dec_invalid(line);
            return r;
        }
        return a->kind == TT_DEC_INF ? *a : tt_dec_special(bsign, TT_DEC_INF);
    }
    tt_dw x, y;
    tt_dw_init(&x);
    tt_dw_init(&y);
    tt_dw_load(&x, a);
    tt_dw_load(&y, b);
    y.sign = bsign;
    int64_t exp = x.exp < y.exp ? x.exp : y.exp;
    bool fits = true;
    if (x.c.n == 0 && y.c.n == 0) {
        x.sign = TT_DEC_MODE == TT_DEC_FLOOR ? x.sign || y.sign : x.sign && y.sign;
        x.exp = exp;
    } else if (x.c.n == 0 || y.c.n == 0) {
        tt_dw *keep = x.c.n ? &x : &y;
        int64_t limit = keep->exp - TT_DEC_PREC - 1;
        fits = tt_dw_rescale(keep, exp > limit ? exp : limit, TT_DEC_HALF_EVEN, line);
        if (keep == &y) {
            x.sign = y.sign;
            x.exp = y.exp;
            tt_bn_assign(&x.c, &y.c);
        }
    } else {
        fits = tt_dec_align(&x, &y, TT_DEC_PREC, line);
        int c = tt_bn_cmp(&x.c, &y.c);
        if (x.sign == y.sign) {
            tt_bn_add(&x.c, &y.c);
        } else if (c == 0) {
            x.c.n = 0;
            x.sign = TT_DEC_MODE == TT_DEC_FLOOR;
        } else if (c > 0) {
            tt_bn_sub(&x.c, &y.c);
        } else {
            tt_bn_sub(&y.c, &x.c);
            tt_bn_assign(&x.c, &y.c);
            x.sign = y.sign;
        }
        x.exp = x.exp < y.exp ? x.exp : y.exp;
        if (c == 0 && a->sign != bsign) x.exp = exp;
    }
    tt_dw_free(&y);
    return tt_dec_done(&x, fits, line);
}

static tt_Decimal tt_add_Decimal(const tt_Decimal *a, const tt_Decimal *b, int line) {
    return tt_dec_addsub(a, b, false, line);
}

static tt_Decimal tt_dec_sub(const tt_Decimal *a, const tt_Decimal *b, int line) {
    return tt_dec_addsub(a, b, true, line);
}

static void tt_dw_mul(tt_dw *x, const tt_dw *y) {
    tt_bn prod;
    tt_bn_init(&prod);
    tt_bn_mul(&prod, &x->c, &y->c);
    tt_bn_assign(&x->c, &prod);
    tt_bn_free(&prod);
    x->exp += y->exp;
}

static tt_Decimal tt_dec_mul(const tt_Decimal *a, const tt_Decimal *b, int line) {
    tt_Decimal r = {0};
    int sign = a->sign ^ b->sign;
    if (a->kind || b->kind) {
        if (tt_nans(a, b, &r, line)) return r;
        const tt_Decimal *other = a->kind == TT_DEC_INF ? b : a;
        if (tt_dec_is_zero(other)) {
            tt_dec_invalid(line);
            return r;
        }
        return tt_dec_special(sign, TT_DEC_INF);
    }
    tt_dw x, y;
    tt_dw_init(&x);
    tt_dw_init(&y);
    tt_dw_load(&x, a);
    tt_dw_load(&y, b);
    tt_dw_mul(&x, &y);
    x.sign = sign;
    tt_dw_free(&y);
    return tt_dec_finish(&x, line);
}

static bool tt_dw_div(tt_dw *x, tt_dw *y, int64_t prec, int line) {
    int64_t ideal = x->exp - y->exp;
    if (x->c.n == 0) {
        x->exp = ideal;
        return true;
    }
    int64_t shift = tt_bn_digits(&y->c) - tt_bn_digits(&x->c) + prec + 1;
    tt_bn q, rem;
    tt_bn_init(&q);
    tt_bn_init(&rem);
    bool fits = tt_bn_shl(shift >= 0 ? &x->c : &y->c, shift >= 0 ? shift : -shift, line);
    if (fits) tt_bn_divmod(&q, &rem, &x->c, &y->c);
    x->exp = ideal - shift;
    if (rem.n) {
        if (tt_bn_last_digit(&q) % 5 == 0) tt_bn_mul_add(&q, 1, 1);
    } else {
        while (x->exp < ideal && q.n && tt_bn_last_digit(&q) == 0) {
            tt_bn_div_small(&q, 10);
            x->exp++;
        }
    }
    tt_bn_assign(&x->c, &q);
    tt_bn_free(&q);
    tt_bn_free(&rem);
    return fits;
}

static tt_Decimal tt_dec_div(const tt_Decimal *a, const tt_Decimal *b, int line) {
    tt_Decimal r = {0};
    int sign = a->sign ^ b->sign;
    if (a->kind || b->kind) {
        if (tt_nans(a, b, &r, line)) return r;
        if (a->kind == TT_DEC_INF && b->kind == TT_DEC_INF) {
            tt_dec_invalid(line);
            return r;
        }
        if (a->kind == TT_DEC_INF) return tt_dec_special(sign, TT_DEC_INF);
        r.sign = (uint8_t)sign;
        r.exp = TT_DEC_ETINY;
        return r;
    }
    if (b->n == 0) {
        if (a->n == 0) tt_dec_undefined(line);
        else tt_dec_by_zero(line);
        return r;
    }
    tt_dw x, y;
    tt_dw_init(&x);
    tt_dw_init(&y);
    tt_dw_load(&x, a);
    tt_dw_load(&y, b);
    bool fits = tt_dw_div(&x, &y, TT_DEC_PREC, line);
    x.sign = sign;
    tt_dw_free(&y);
    return tt_dec_done(&x, fits, line);
}

static int64_t tt_dw_adjusted(const tt_dw *w) { return w->exp + tt_bn_digits(&w->c) - 1; }

static bool tt_dec_divide(const tt_Decimal *a, const tt_Decimal *b, tt_Decimal *quo, tt_Decimal *rem, int line) {
    tt_dw x, y;
    tt_dw_init(&x);
    tt_dw_init(&y);
    tt_dw_load(&x, a);
    tt_dw_load(&y, b);
    int sign = a->sign ^ b->sign;
    bool inf = b->kind == TT_DEC_INF;
    int64_t ideal = inf || x.exp < y.exp ? x.exp : y.exp;
    int64_t diff = tt_dw_adjusted(&x) - tt_dw_adjusted(&y);
    bool ok = true;
    if (x.c.n == 0 || inf || diff <= -2) {
        *quo = (tt_Decimal){0};
        quo->sign = (uint8_t)sign;
        tt_dw_rescale(&x, ideal, TT_DEC_HALF_EVEN, line);
        *rem = tt_dw_take(&x);
    } else {
        tt_bn q, r;
        tt_bn_init(&q);
        tt_bn_init(&r);
        bool fits = true;
        if (diff <= TT_DEC_PREC) {
            int64_t gap = x.exp - y.exp;
            fits = tt_bn_shl(gap >= 0 ? &x.c : &y.c, gap >= 0 ? gap : -gap, line);
            if (fits) tt_bn_divmod(&q, &r, &x.c, &y.c);
        }
        ok = fits && diff <= TT_DEC_PREC && tt_bn_digits(&q) <= TT_DEC_PREC;
        if (ok) {
            tt_dw qw, rw;
            tt_dw_init(&qw);
            tt_dw_init(&rw);
            tt_bn_assign(&qw.c, &q);
            qw.sign = sign;
            tt_bn_assign(&rw.c, &r);
            rw.sign = a->sign;
            rw.exp = ideal;
            *quo = tt_dw_take(&qw);
            *rem = tt_dw_take(&rw);
        } else if (fits) {
            tt_dec_impossible(line);
        }
        tt_bn_free(&q);
        tt_bn_free(&r);
        tt_dw_free(&x);
    }
    tt_dw_free(&y);
    if (!ok) {
        *quo = (tt_Decimal){0};
        *rem = (tt_Decimal){0};
    }
    return ok;
}

static void tt_dec_over_zero(const tt_Decimal *a, bool rest, int line) {
    if (tt_dec_is_zero(a)) tt_dec_undefined(line);
    else if (rest) tt_dec_invalid(line);
    else tt_dec_by_zero(line);
}

static tt_Decimal tt_dec_floordiv(const tt_Decimal *a, const tt_Decimal *b, int line) {
    tt_Decimal r = {0}, rem = {0};
    if (a->kind || b->kind) {
        if (tt_nans(a, b, &r, line)) return r;
        if (a->kind == TT_DEC_INF) {
            if (b->kind == TT_DEC_INF) tt_dec_invalid(line);
            else r = tt_dec_special(a->sign ^ b->sign, TT_DEC_INF);
            return r;
        }
    }
    if (tt_dec_is_zero(b)) {
        tt_dec_over_zero(a, false, line);
        return r;
    }
    if (tt_dec_divide(a, b, &r, &rem, line)) tt_drop_Decimal(&rem);
    return r;
}

static tt_Decimal tt_dec_mod(const tt_Decimal *a, const tt_Decimal *b, int line) {
    tt_Decimal r = {0}, quo = {0};
    if (a->kind || b->kind) {
        if (tt_nans(a, b, &r, line)) return r;
        if (a->kind == TT_DEC_INF) {
            tt_dec_invalid(line);
            return r;
        }
    }
    if (tt_dec_is_zero(b)) {
        tt_dec_over_zero(a, true, line);
        return r;
    }
    if (!tt_dec_divide(a, b, &quo, &r, line)) return r;
    tt_drop_Decimal(&quo);
    tt_dw w;
    tt_dw_init(&w);
    tt_dw_load(&w, &r);
    tt_drop_Decimal(&r);
    return tt_dec_finish(&w, line);
}

static tt_Decimal tt_dec_signed(const tt_Decimal *a, int sign, int line) {
    tt_Decimal r = {0};
    if (tt_nan(a, &r, line)) return r;
    tt_dw w;
    tt_dw_init(&w);
    tt_dw_load(&w, a);
    w.sign = w.kind == TT_DEC_FINITE && w.c.n == 0 && TT_DEC_MODE != TT_DEC_FLOOR ? 0 : sign;
    return tt_dec_finish(&w, line);
}

static tt_Decimal tt_dec_neg(const tt_Decimal *a, int line) { return tt_dec_signed(a, !a->sign, line); }

static tt_Decimal tt_dec_pos(const tt_Decimal *a, int line) { return tt_dec_signed(a, a->sign, line); }

static tt_Decimal tt_dec_abs(const tt_Decimal *a, int line) { return tt_dec_signed(a, 0, line); }

static tt_Decimal tt_dec_quantize(const tt_Decimal *a, const tt_Decimal *q, int mode, int line) {
    tt_Decimal r = {0};
    if (a->kind || q->kind) {
        if (tt_nans(a, q, &r, line)) return r;
        if (a->kind == TT_DEC_INF && q->kind == TT_DEC_INF) return *a;
        tt_dec_invalid(line);
        return r;
    }
    if (q->exp < TT_DEC_ETINY || q->exp > TT_DEC_EMAX) {
        tt_dec_invalid(line);
        return r;
    }
    tt_dw w;
    tt_dw_init(&w);
    tt_dw_load(&w, a);
    if (w.c.n == 0) {
        w.exp = q->exp;
        return tt_dec_finish(&w, line);
    }
    int64_t adjusted = tt_dw_adjusted(&w);
    if (adjusted > TT_DEC_EMAX || adjusted - q->exp + 1 > TT_DEC_PREC) {
        tt_dw_free(&w);
        tt_dec_invalid(line);
        return r;
    }
    if (!tt_dw_rescale(&w, q->exp, mode, line)) return tt_dec_done(&w, false, line);
    if (tt_dw_adjusted(&w) > TT_DEC_EMAX || tt_bn_digits(&w.c) > TT_DEC_PREC) {
        tt_dw_free(&w);
        tt_dec_invalid(line);
        return r;
    }
    return tt_dec_finish(&w, line);
}

static tt_Decimal tt_dec_normalize(const tt_Decimal *a, int line) {
    tt_Decimal r = {0};
    if (a->kind) {
        if (tt_nan(a, &r, line)) return r;
        return *a;
    }
    tt_dw w;
    tt_dw_init(&w);
    tt_dw_load(&w, a);
    if (!tt_dw_fix(&w, line)) {
        tt_dw_free(&w);
        return r;
    }
    if (w.c.n == 0) {
        w.exp = 0;
        return tt_dw_take(&w);
    }
    while (w.exp < TT_DEC_EMAX && tt_bn_last_digit(&w.c) == 0) {
        tt_bn_div_small(&w.c, 10);
        w.exp++;
    }
    return tt_dw_take(&w);
}

static tt_Decimal tt_dec_integral(const tt_Decimal *a, int mode, int line) {
    tt_Decimal r = {0};
    if (a->kind) {
        if (tt_nan(a, &r, line)) return r;
        return *a;
    }
    tt_dw w;
    tt_dw_init(&w);
    tt_dw_load(&w, a);
    if (w.exp < 0) tt_dw_rescale(&w, 0, mode, line);
    return tt_dw_take(&w);
}

static tt_Decimal tt_dec_scaleb(const tt_Decimal *a, int64_t by, int line) {
    tt_Decimal r = {0};
    int64_t most = 2 * (TT_DEC_EMAX + TT_DEC_PREC);
    if (tt_nan(a, &r, line)) return r;
    if (by > most || by < -most) {
        tt_dec_invalid(line);
        return r;
    }
    if (a->kind == TT_DEC_INF) return *a;
    tt_dw w;
    tt_dw_init(&w);
    tt_dw_load(&w, a);
    w.exp += by;
    return tt_dec_finish(&w, line);
}

static int64_t tt_dec_adjusted(const tt_Decimal *a) {
    if (a->kind != TT_DEC_FINITE) return 0;
    tt_dw w;
    tt_dw_init(&w);
    tt_dw_load(&w, a);
    int64_t r = tt_dw_adjusted(&w);
    tt_dw_free(&w);
    return r;
}

static bool tt_dw_step(tt_dw *p, const tt_dw *by, int64_t prec) {
    tt_dw_mul(p, by);
    return tt_dw_round(p, prec, TT_DEC_HALF_EVEN);
}

static bool tt_dw_power(tt_dw *p, const tt_dw *base, uint64_t m, int64_t prec) {
    uint64_t bit = 1;
    while (m / 2 >= bit) bit *= 2;
    while ((bit /= 2) && p->c.n)
        if (!tt_dw_step(p, p, prec) || ((m & bit) && !tt_dw_step(p, base, prec))) return false;
    return true;
}

static tt_Decimal tt_dec_pow(const tt_Decimal *a, int64_t n, int line) {
    tt_Decimal r = {0};
    if (a->kind && tt_nans(a, NULL, &r, line)) return r;
    if (n == 0) {
        if (tt_dec_is_zero(a)) tt_dec_invalid(line);
        else r = tt_dec_from_int(1);
        return r;
    }
    int sign = a->sign && (n & 1);
    if (a->kind || a->n == 0) return tt_dec_special(sign, (a->kind != 0) == (n > 0) ? TT_DEC_INF : TT_DEC_FINITE);
    uint64_t m = tt_magnitude(n);
    int64_t prec = TT_DEC_PREC + 2 + (n < 0);
    for (uint64_t k = m; k; k /= 10) prec++;
    tt_dw base, p;
    tt_dw_init(&base);
    tt_dw_init(&p);
    tt_dw_load(&base, a);
    bool ok = true;
    if (n < 0) {
        tt_bn_set(&p.c, 1);
        ok = tt_dw_div(&p, &base, prec, line) && tt_dw_round(&p, prec, TT_DEC_HALF_EVEN);
        tt_bn_assign(&base.c, &p.c);
        base.exp = p.exp;
    } else {
        tt_dw_load(&p, a);
    }
    ok = ok && tt_dw_power(&p, &base, m, prec);
    tt_dw_free(&base);
    p.sign = sign;
    if (ok) return tt_dec_finish(&p, line);
    tt_dw_free(&p);
    if (!tt_unwinding) tt_dec_overflow(line);
    return r;
}

static bool tt_bn_root(tt_bn *n, const tt_bn *c, int64_t digits, int line) {
    tt_bn q, rem;
    tt_bn_init(&q);
    tt_bn_init(&rem);
    tt_bn_set(n, 1);
    tt_bn_shl(n, digits, line);
    for (tt_bn_divmod(&q, &rem, c, n); tt_bn_cmp(n, &q) > 0; tt_bn_divmod(&q, &rem, c, n)) {
        tt_bn_add(n, &q);
        tt_bn_div_small(n, 2);
    }
    bool exact = rem.n == 0 && tt_bn_cmp(n, &q) == 0;
    tt_bn_free(&q);
    tt_bn_free(&rem);
    return exact;
}

static bool tt_dw_sqrt(tt_dw *w, int64_t prec, int line) {
    int odd = w->exp & 1;
    int64_t exp = (w->exp - odd) / 2, digits = tt_bn_digits(&w->c);
    int64_t shift = prec - (odd ? digits / 2 + 1 : (digits + 1) / 2);
    bool whole = true;
    if (odd) tt_bn_mul_add(&w->c, 10, 0);
    if (shift >= 0 && !tt_bn_shl(&w->c, 2 * shift, line)) return false;
    if (shift < 0) whole = tt_bn_chop(&w->c, -2 * shift) == 0;
    tt_bn n;
    tt_bn_init(&n);
    bool exact = tt_bn_root(&n, &w->c, prec, line) && whole;
    if (!exact && tt_bn_last_digit(&n) % 5 == 0) tt_bn_mul_add(&n, 1, 1);
    if (exact && shift >= 0) tt_bn_chop(&n, shift);
    if (exact && shift < 0) tt_bn_shl(&n, -shift, line);
    tt_bn_assign(&w->c, &n);
    tt_bn_free(&n);
    w->exp = exact ? exp : exp - shift;
    return true;
}

static tt_Decimal tt_dec_sqrt(const tt_Decimal *a, int line) {
    tt_Decimal r = {0};
    if (a->kind && tt_nan(a, &r, line)) return r;
    if (a->sign && !tt_dec_is_zero(a)) {
        tt_dec_invalid(line);
        return r;
    }
    if (a->kind) return *a;
    tt_dw w;
    tt_dw_init(&w);
    tt_dw_load(&w, a);
    if (w.c.n == 0) w.exp = (w.exp - (w.exp & 1)) / 2;
    else if (!tt_dw_sqrt(&w, TT_DEC_PREC + 1, line)) return tt_dec_done(&w, false, line);
    tt_dw_round(&w, TT_DEC_PREC, TT_DEC_HALF_EVEN);
    return tt_dw_take(&w);
}

static const char *const tt_dec_modes[8] = {
    "ROUND_HALF_EVEN", "ROUND_HALF_UP", "ROUND_HALF_DOWN", "ROUND_DOWN",
    "ROUND_UP",        "ROUND_CEILING", "ROUND_FLOOR",     "ROUND_05UP",
};

static int tt_dec_code(const tt_str *name, int line) {
    for (int i = 0; i < 8; i++)
        if (name->len == (int64_t)strlen(tt_dec_modes[i]) && !memcmp(name->ptr, tt_dec_modes[i], (size_t)name->len)) return i;
    tt_raise(TT_TYPE_ERROR,
             "valid values for rounding are:\n  [ROUND_CEILING, ROUND_FLOOR, ROUND_UP, ROUND_DOWN,\n"
             "   ROUND_HALF_UP, ROUND_HALF_DOWN, ROUND_HALF_EVEN,\n   ROUND_05UP]",
             line);
    return -1;
}

static tt_Decimal tt_dec_quantize_by(const tt_Decimal *a, const tt_Decimal *q, const tt_str *rounding, int line) {
    int mode = tt_dec_code(rounding, line);
    return mode < 0 ? (tt_Decimal){0} : tt_dec_quantize(a, q, mode, line);
}

static tt_Decimal tt_dec_integral_by(const tt_Decimal *a, const tt_str *rounding, int line) {
    int mode = tt_dec_code(rounding, line);
    return mode < 0 ? (tt_Decimal){0} : tt_dec_integral(a, mode, line);
}
