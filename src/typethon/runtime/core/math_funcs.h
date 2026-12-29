#define TT_PI 3.141592653589793238462643383279502884

static double tt_degrees(double x) { return x * (180.0 / TT_PI); }

static double tt_radians(double x) { return x * (TT_PI / 180.0); }

static bool tt_isclose(double a, double b, double rel_tol, double abs_tol, int line) {
    if (rel_tol < 0.0 || abs_tol < 0.0) {
        tt_raise(TT_VALUE_ERROR, "tolerances must be non-negative", line);
        return false;
    }
    if (a == b) return true;
    if (isinf(a) || isinf(b)) return false;
    double diff = fabs(b - a);
    return diff <= fabs(rel_tol * b) || diff <= fabs(rel_tol * a) || diff <= abs_tol;
}

static double tt_vector_norm_v311(int64_t n, double *vec, double max, bool found_nan) {
    const double t27 = 134217729.0;
    double x, scale, oldcsum, csum = 1.0, frac1 = 0.0, frac2 = 0.0, frac3 = 0.0, t, hi, lo, h;
    int max_e;
    if (isinf(max)) return max;
    if (found_nan) return NAN;
    if (max == 0.0 || n <= 1) return max;
    frexp(max, &max_e);
    if (max_e < -1023) {
        for (int64_t i = 0; i < n; i++) {
            x = vec[i] / max;
            x = x * x;
            oldcsum = csum;
            csum += x;
            frac1 += (oldcsum - csum) + x;
        }
        return max * sqrt(csum - 1.0 + frac1);
    }
    scale = ldexp(1.0, -max_e);
    for (int64_t i = 0; i < n; i++) {
        x = vec[i] * scale;
        t = x * t27;
        hi = t - (t - x);
        lo = x - hi;
        x = hi * hi;
        oldcsum = csum;
        csum += x;
        frac1 += (oldcsum - csum) + x;
        x = 2.0 * hi * lo;
        oldcsum = csum;
        csum += x;
        frac2 += (oldcsum - csum) + x;
        frac3 += lo * lo;
    }
    h = sqrt(csum - 1.0 + (frac1 + frac2 + frac3));
    t = h * t27;
    hi = t - (t - h);
    lo = h - hi;
    double parts[3] = {-hi * hi, -2.0 * hi * lo, -lo * lo}, *fracs[3] = {&frac1, &frac2, &frac3};
    for (int k = 0; k < 3; k++) {
        oldcsum = csum;
        csum += parts[k];
        *fracs[k] += (oldcsum - csum) + parts[k];
    }
    x = csum - 1.0 + (frac1 + frac2 + frac3);
    return (h + x / (2.0 * h)) / scale;
}

static double tt_vector_norm_v312(int64_t n, double *vec, double max, bool found_nan) {
    double x, h, scale, csum = 1.0, frac1 = 0.0, frac2 = 0.0, hi, lo, sum, err;
    int max_e;
    if (isinf(max)) return max;
    if (found_nan) return NAN;
    if (max == 0.0 || n <= 1) return max;
    frexp(max, &max_e);
    if (max_e < -1023) {
        for (int64_t i = 0; i < n; i++) vec[i] /= DBL_MIN;
        return DBL_MIN * tt_vector_norm_v312(n, vec, max / DBL_MIN, found_nan);
    }
    scale = ldexp(1.0, -max_e);
    for (int64_t i = 0; i < n; i++) {
        x = vec[i] * scale;
        hi = x * x;
        lo = fma(x, x, -hi);
        sum = csum + hi;
        err = (csum - sum) + hi;
        csum = sum;
        frac1 += lo;
        frac2 += err;
    }
    h = sqrt(csum - 1.0 + (frac1 + frac2));
    hi = -h * h;
    lo = fma(-h, h, -hi);
    sum = csum + hi;
    err = (csum - sum) + hi;
    csum = sum;
    frac1 += lo;
    frac2 += err;
    x = csum - 1.0 + (frac1 + frac2);
    h += x / (2.0 * h);
    return h / scale;
}

#define TT_HYPOT(version) \
    static double tt_hypot_##version(double *vec, int64_t n) { \
        double max = 0.0; \
        bool found_nan = false; \
        for (int64_t i = 0; i < n; i++) { \
            vec[i] = fabs(vec[i]); \
            found_nan |= isnan(vec[i]); \
            if (vec[i] > max) max = vec[i]; \
        } \
        return tt_vector_norm_##version(n, vec, max, found_nan); \
    }

TT_HYPOT(v311)
TT_HYPOT(v312)

#define TT_DIST(name, norm, P, Q) \
    static double name(const P *p, int64_t n, const Q *q, int64_t m, int line) { \
        if (n != m) { \
            tt_raise(TT_VALUE_ERROR, "both points must have the same number of dimensions", line); \
            return 0.0; \
        } \
        double stack[16], *diffs = n <= 16 ? stack : tt_alloc((size_t)tt_size(0, n, sizeof(double))); \
        for (int64_t i = 0; i < n; i++) diffs[i] = (double)p[i] - (double)q[i]; \
        double r = norm(diffs, n); \
        if (diffs != stack) tt_free(diffs); \
        return r; \
    }

TT_DIST(tt_dist_ff_v311, tt_hypot_v311, double, double)
TT_DIST(tt_dist_fi_v311, tt_hypot_v311, double, int64_t)
TT_DIST(tt_dist_if_v311, tt_hypot_v311, int64_t, double)
TT_DIST(tt_dist_ii_v311, tt_hypot_v311, int64_t, int64_t)
TT_DIST(tt_dist_ff_v312, tt_hypot_v312, double, double)
TT_DIST(tt_dist_fi_v312, tt_hypot_v312, double, int64_t)
TT_DIST(tt_dist_if_v312, tt_hypot_v312, int64_t, double)
TT_DIST(tt_dist_ii_v312, tt_hypot_v312, int64_t, int64_t)

#define TT_HYPOT_ITEMS(name, norm, P) \
    static double name(const P *p, int64_t n) { \
        double stack[16], *held = n <= 16 ? stack : tt_alloc((size_t)tt_size(0, n, sizeof(double))); \
        for (int64_t i = 0; i < n; i++) held[i] = (double)p[i]; \
        double r = norm(held, n); \
        if (held != stack) tt_free(held); \
        return r; \
    }

TT_HYPOT_ITEMS(tt_hypot_f_v311, tt_hypot_v311, double)
TT_HYPOT_ITEMS(tt_hypot_i_v311, tt_hypot_v311, int64_t)
TT_HYPOT_ITEMS(tt_hypot_f_v312, tt_hypot_v312, double)
TT_HYPOT_ITEMS(tt_hypot_i_v312, tt_hypot_v312, int64_t)

typedef struct {
    double *partials;
    int64_t used, cap;
    double stack[32], special, inf_sum;
} tt_msum;

static void tt_msum_release(tt_msum *s) {
    if (s->partials != s->stack) tt_free(s->partials);
}

static void tt_msum_add(tt_msum *s, double x) {
    double xsave = x, hi, y, t, lo;
    int64_t i = 0;
    for (int64_t j = 0; j < s->used; j++) {
        y = s->partials[j];
        if (fabs(x) < fabs(y)) {
            t = x;
            x = y;
            y = t;
        }
        hi = x + y;
        lo = y - (hi - x);
        if (lo != 0.0) s->partials[i++] = lo;
        x = hi;
    }
    s->used = i;
    if (x == 0.0) return;
    if (!isfinite(x)) {
        if (isinf(xsave)) s->inf_sum += xsave;
        s->special += isfinite(xsave) ? x : xsave;
        s->used = 0;
        return;
    }
    if (s->used >= s->cap) {
        s->cap = s->cap * 2;
        double *grown = tt_alloc((size_t)tt_size(0, s->cap, sizeof(double)));
        memcpy(grown, s->partials, sizeof(double) * (size_t)s->used);
        tt_msum_release(s);
        s->partials = grown;
    }
    s->partials[s->used++] = x;
}

static double tt_msum_end(tt_msum *s) {
    double result = 0.0, x, y, lo = 0.0, hi;
    int64_t n = s->used;
    if (s->special != 0.0) result = isnan(s->inf_sum) ? NAN : s->special;
    else if (n > 0) {
        hi = s->partials[--n];
        while (n > 0) {
            x = hi;
            y = s->partials[--n];
            hi = x + y;
            lo = y - (hi - x);
            if (lo != 0.0) break;
        }
        if (n > 0 && ((lo < 0.0 && s->partials[n - 1] < 0.0) || (lo > 0.0 && s->partials[n - 1] > 0.0))) {
            y = lo * 2.0;
            x = hi + y;
            if (y == x - hi) hi = x;
        }
        result = hi;
    }
    tt_msum_release(s);
    return result;
}

static double tt_fsum_floats(const double *data, int64_t n) {
    tt_msum s = {.cap = 32};
    s.partials = s.stack;
    for (int64_t i = 0; i < n; i++) tt_msum_add(&s, data[i]);
    return tt_msum_end(&s);
}

static double tt_fsum_ints(const int64_t *data, int64_t n) {
    tt_msum s = {.cap = 32};
    s.partials = s.stack;
    for (int64_t i = 0; i < n; i++) tt_msum_add(&s, (double)data[i]);
    return tt_msum_end(&s);
}

static int64_t tt_prod_int(const int64_t *data, int64_t n, int64_t start, int line) {
    for (int64_t i = 0; i < n; i++)
        if (__builtin_mul_overflow(start, data[i], &start)) {
            tt_too_big(line);
            break;
        }
    return start;
}

static double tt_prod_float(const double *data, int64_t n, double start) {
    for (int64_t i = 0; i < n; i++) start *= data[i];
    return start;
}

static uint64_t tt_ugcd(uint64_t a, uint64_t b) {
    while (b) {
        uint64_t r = a % b;
        a = b;
        b = r;
    }
    return a;
}

static uint64_t tt_uabs(int64_t a) { return a < 0 ? 0 - (uint64_t)a : (uint64_t)a; }

static int64_t tt_unsigned_result(uint64_t r, int line) {
    if (r > (uint64_t)INT64_MAX) tt_too_big(line);
    return (int64_t)r;
}

static int64_t tt_gcd(int64_t a, int64_t b, int line) { return tt_unsigned_result(tt_ugcd(tt_uabs(a), tt_uabs(b)), line); }

static int64_t tt_lcm(int64_t a, int64_t b, int line) {
    uint64_t x = tt_uabs(a), y = tt_uabs(b), g = tt_ugcd(x, y);
    if (g == 0) return 0;
    unsigned __int128 r = (unsigned __int128)(x / g) * y;
    return tt_unsigned_result(r > UINT64_MAX ? UINT64_MAX : (uint64_t)r, line);
}

#define TT_JOINED_ITEMS(name, join, empty) \
    static int64_t name(const int64_t *xs, int64_t n, int line) { \
        int64_t r = n > 0 ? xs[0] : empty; \
        if (n == 1) return join(r, empty, line); \
        for (int64_t i = 1; i < n && !tt_unwinding; i++) r = join(r, xs[i], line); \
        return r; \
    }

TT_JOINED_ITEMS(tt_gcd_items, tt_gcd, 0)
TT_JOINED_ITEMS(tt_lcm_items, tt_lcm, 1)

static int64_t tt_isqrt(int64_t n, int line) {
    if (n < 0) {
        tt_raise(TT_VALUE_ERROR, "isqrt() argument must be nonnegative", line);
        return 0;
    }
    uint64_t r = (uint64_t)sqrt((double)n);
    while ((unsigned __int128)r * r > (uint64_t)n) r--;
    while ((unsigned __int128)(r + 1) * (r + 1) <= (uint64_t)n) r++;
    return (int64_t)r;
}

static bool tt_counts_ok(int64_t n, int64_t k, int line) {
    if (n < 0) tt_raise(TT_VALUE_ERROR, "n must be a non-negative integer", line);
    else if (k < 0) tt_raise(TT_VALUE_ERROR, "k must be a non-negative integer", line);
    return n >= 0 && k >= 0;
}

static int64_t tt_perm(int64_t n, int64_t k, int line) {
    if (!tt_counts_ok(n, k, line)) return 0;
    int64_t r = 1;
    if (k > n) return 0;
    for (int64_t i = 0; i < k; i++)
        if (__builtin_mul_overflow(r, n - i, &r)) {
            tt_too_big(line);
            return 0;
        }
    return r;
}

static int64_t tt_factorial(int64_t n, int line) {
    if (n < 0) {
        tt_raise(TT_VALUE_ERROR, "factorial() not defined for negative values", line);
        return 0;
    }
    return tt_perm(n, n, line);
}

static int64_t tt_comb(int64_t n, int64_t k, int line) {
    if (!tt_counts_ok(n, k, line) || k > n) return 0;
    if (k > n - k) k = n - k;
    unsigned __int128 r = 1;
    for (int64_t i = 0; i < k; i++) {
        r = r * (uint64_t)(n - i) / (uint64_t)(i + 1);
        if (r > (uint64_t)INT64_MAX) {
            tt_too_big(line);
            return 0;
        }
    }
    return (int64_t)r;
}

static uint64_t tt_mulmod(uint64_t a, uint64_t b, uint64_t m) { return (uint64_t)((unsigned __int128)a * b % m); }

static bool tt_invert(uint64_t a, uint64_t m, uint64_t *inverse) {
    __int128 old_r = (__int128)a, r = (__int128)m, old_s = 1, s = 0;
    while (r != 0) {
        __int128 q = old_r / r, t = old_r - q * r;
        old_r = r;
        r = t;
        t = old_s - q * s;
        old_s = s;
        s = t;
    }
    if (old_r != 1) return false;
    *inverse = (uint64_t)(old_s < 0 ? old_s + (__int128)m : old_s);
    return true;
}

static int64_t tt_pow_mod(int64_t base, int64_t exp, int64_t mod, int line) {
    if (mod == 0) {
        tt_raise(TT_VALUE_ERROR, "pow() 3rd argument cannot be 0", line);
        return 0;
    }
    uint64_t m = tt_uabs(mod), e = tt_uabs(exp), b = base >= 0 ? (uint64_t)base % m : (m - tt_uabs(base) % m) % m;
    uint64_t inverse = b;
    if (exp < 0 && m != 1 && !tt_invert(b, m, &inverse)) {
        tt_raise(TT_VALUE_ERROR, "base is not invertible for the given modulus", line);
        return 0;
    }
    if (exp < 0) b = inverse;
    uint64_t r = 1 % m;
    for (; e; e >>= 1, b = tt_mulmod(b, b, m))
        if (e & 1) r = tt_mulmod(r, b, m);
    return mod < 0 && r != 0 ? (int64_t)(r - m) : (int64_t)r;
}

static double tt_ulp(double x) {
    if (isnan(x)) return x;
    x = fabs(x);
    if (isinf(x)) return x;
    double next = nextafter(x, INFINITY);
    return isinf(next) ? x - nextafter(x, -INFINITY) : next - x;
}

static double tt_modf_frac(double x) {
    double whole;
    return modf(x, &whole);
}

static double tt_frexp_mant(double x) {
    int e;
    return isfinite(x) ? frexp(x, &e) : x;
}

static int64_t tt_frexp_exp(double x) {
    int e = 0;
    if (isfinite(x)) frexp(x, &e);
    return e;
}

static double tt_ldexp(double x, int64_t e) { return ldexp(x, e > 100000 ? 100000 : e < -100000 ? -100000 : (int)e); }

static int64_t tt_int_bit_length(int64_t x, int line) {
    uint64_t u = tt_uabs(x);
    return u ? 64 - __builtin_clzll(u) : 0;
}

static int64_t tt_int_bit_count(int64_t x, int line) { return __builtin_popcountll(tt_uabs(x)); }
static int64_t tt_int_same(int64_t x, int line) { return x; }
static int64_t tt_int_zero(int64_t x, int line) { return 0; }
static int64_t tt_int_one(int64_t x, int line) { return 1; }
static bool tt_int_true(int64_t x, int line) { return true; }
static double tt_float_same(double x, int line) { return x; }
static double tt_float_zero(double x, int line) { return 0.0; }
static bool tt_float_is_integer(double x, int line) { return isfinite(x) && x == floor(x); }

static int tt_ratio(double x, int64_t *num, int64_t *den) {
    if (isnan(x)) return 1;
    if (isinf(x)) return 2;
    int e;
    int64_t n = (int64_t)ldexp(frexp(x, &e), 53);
    e -= 53;
    for (; n != 0 && (n & 1) == 0 && e < 0; e++) n /= 2;
    *num = n;
    *den = 1;
    if (n == 0) return 0;
    if (e >= 0) {
        for (int i = 0; i < e; i++)
            if (__builtin_mul_overflow(n, 2, &n)) return 3;
        *num = n;
        return 0;
    }
    if (e < -62) return 3;
    *den = (int64_t)1 << -e;
    return 0;
}

static int64_t tt_ratio_num(double x, int line) {
    int64_t num, den;
    int status = tt_ratio(x, &num, &den);
    if (status == 1) tt_raise(TT_VALUE_ERROR, "cannot convert NaN to integer ratio", line);
    else if (status == 2) tt_raise(TT_OVERFLOW_ERROR, "cannot convert Infinity to integer ratio", line);
    else if (status == 3) tt_too_big(line);
    return status ? 0 : num;
}

static int64_t tt_ratio_den(double x) {
    int64_t num, den;
    return tt_ratio(x, &num, &den) ? 1 : den;
}

static int64_t tt_pyhash_float(double v) {
    const uint64_t modulus = 2305843009213693951ULL;
    if (isinf(v)) return v > 0 ? 314159 : -314159;
    if (isnan(v)) return 0;
    int e;
    double m = frexp(v, &e);
    int64_t sign = 1;
    if (m < 0) {
        sign = -1;
        m = -m;
    }
    uint64_t x = 0;
    while (m != 0.0) {
        x = ((x << 28) & modulus) | x >> 33;
        m *= 268435456.0;
        e -= 28;
        uint64_t y = (uint64_t)m;
        m -= (double)y;
        x += y;
        if (x >= modulus) x -= modulus;
    }
    e = e >= 0 ? e % 61 : 60 - ((-1 - e) % 61);
    x = ((x << e) & modulus) | x >> (61 - e);
    int64_t h = (int64_t)x * sign;
    return h == -1 ? -2 : h;
}

static tt_str tt_float_hex(double x, int line) {
    if (isnan(x)) return tt_str_new("nan", 3);
    if (isinf(x)) return x < 0 ? tt_str_new("-inf", 4) : tt_str_new("inf", 3);
    uint64_t bits;
    memcpy(&bits, &x, sizeof bits);
    int exp = (int)((bits >> 52) & 0x7ff);
    uint64_t frac = bits & 0xfffffffffffffULL;
    if (exp == 0 && frac == 0) return (bits >> 63) ? tt_str_new("-0x0.0p+0", 9) : tt_str_new("0x0.0p+0", 8);
    int e = exp != 0 ? exp - 1023 : -1022;
    char buf[48];
    int n = snprintf(buf, sizeof buf, "%s0x%d.%013llxp%+d", (bits >> 63) ? "-" : "", exp != 0, (unsigned long long)frac, e);
    return tt_str_new(buf, n);
}

static bool tt_word_is(const char *q, size_t n, const char *word) {
    if (n != strlen(word)) return false;
    for (size_t i = 0; i < n; i++)
        if (tt_tolower((unsigned char)q[i]) != word[i]) return false;
    return true;
}

static double tt_float_fromhex(tt_str *s, int line) {
    const char *end = s->ptr + s->len, *p = s->ptr;
    tt_trim(&p, &end);
    bool negative = p < end && *p == '-';
    if (p < end && (*p == '+' || *p == '-')) p++;
    size_t rest = (size_t)(end - p);
    if (tt_word_is(p, rest, "inf") || tt_word_is(p, rest, "infinity")) return negative ? -INFINITY : INFINITY;
    if (tt_word_is(p, rest, "nan")) return NAN;
    if (rest >= 2 && p[0] == '0' && (p[1] == 'x' || p[1] == 'X')) p += 2;
    const char *m = p;
    int digits = 0;
    for (; m < end && tt_isxdigit((unsigned char)*m); m++) digits++;
    if (m < end && *m == '.') {
        for (m++; m < end && tt_isxdigit((unsigned char)*m); m++) digits++;
    }
    bool ok = digits > 0;
    if (ok && m < end && (*m == 'p' || *m == 'P')) {
        m++;
        if (m < end && (*m == '+' || *m == '-')) m++;
        const char *first = m;
        while (m < end && tt_isdigit((unsigned char)*m)) m++;
        ok = m > first;
    }
    if (!ok || m != end) {
        tt_raise(TT_VALUE_ERROR, "invalid hexadecimal floating-point string", line);
        return 0.0;
    }
    size_t n = (size_t)(end - p);
    char *text = tt_alloc((size_t)tt_size(3, (int64_t)n, 1));
    memcpy(text, "0x", 2);
    memcpy(text + 2, p, n);
    text[n + 2] = 0;
    double r = tt_text_float(text);
    tt_free(text);
    if (isinf(r)) {
        tt_raise(TT_OVERFLOW_ERROR, "hexadecimal value too large to represent as a float", line);
        return 0.0;
    }
    return negative ? -r : r;
}
