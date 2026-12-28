#include <math.h>
#include <time.h>

static uint32_t tt_mt_mix(int64_t *st, int a, int b) {
    uint32_t y = ((uint32_t)st[a] & 0x80000000U) | ((uint32_t)st[b] & 0x7fffffffU);
    return (y >> 1) ^ ((y & 1U) ? 0x9908b0dfU : 0U);
}

static uint32_t tt_mt_next(int64_t *st) {
    if (st[624] >= 624) {
        int kk = 0;
        for (; kk < 227; kk++) st[kk] = (int64_t)((uint32_t)st[kk + 397] ^ tt_mt_mix(st, kk, kk + 1));
        for (; kk < 623; kk++) st[kk] = (int64_t)((uint32_t)st[kk - 227] ^ tt_mt_mix(st, kk, kk + 1));
        st[623] = (int64_t)((uint32_t)st[396] ^ tt_mt_mix(st, 623, 0));
        st[624] = 0;
    }
    int64_t at = st[624]++;
    uint32_t y = (uint32_t)st[at];
    y ^= y >> 11;
    y ^= (y << 7) & 0x9d2c5680U;
    y ^= (y << 15) & 0xefc60000U;
    y ^= y >> 18;
    return y;
}

static void tt_mt_genrand(int64_t *st, uint32_t s) {
    st[0] = s;
    for (int i = 1; i < 624; i++) {
        uint32_t p = (uint32_t)st[i - 1];
        st[i] = (int64_t)(1812433253U * (p ^ (p >> 30)) + (uint32_t)i);
    }
    st[624] = 624;
}

static void tt_mt_by_array(int64_t *st, const uint32_t *key, int n) {
    tt_mt_genrand(st, 19650218U);
    int i = 1, j = 0;
    for (int k = n > 624 ? n : 624; k; k--) {
        uint32_t p = (uint32_t)st[i - 1];
        st[i] = (int64_t)(((uint32_t)st[i] ^ ((p ^ (p >> 30)) * 1664525U)) + key[j] + (uint32_t)j);
        i++;
        j++;
        if (i >= 624) {
            st[0] = st[623];
            i = 1;
        }
        if (j >= n) j = 0;
    }
    for (int k = 623; k; k--) {
        uint32_t p = (uint32_t)st[i - 1];
        st[i] = (int64_t)(((uint32_t)st[i] ^ ((p ^ (p >> 30)) * 1566083941U)) - (uint32_t)i);
        i++;
        if (i >= 624) {
            st[0] = st[623];
            i = 1;
        }
    }
    st[0] = 0x80000000U;
}

static void tt_rng_seed(int64_t *st, int64_t a) {
    uint64_t n = a < 0 ? 0 - (uint64_t)a : (uint64_t)a;
    uint32_t key[2] = {(uint32_t)n, (uint32_t)(n >> 32)};
    tt_mt_by_array(st, key, (n >> 32) ? 2 : 1);
    st[625] = 0;
}

static void tt_rng_reseed(int64_t *st) {
    uint64_t seed;
    if (!tt_entropy(&seed, sizeof seed)) seed = (uint64_t)time(NULL) * 2654435761U + (uint64_t)getpid();
    tt_rng_seed(st, (int64_t)(seed >> 1));
}

static int64_t tt_rng_state[627];
static bool tt_rng_ready;

static int64_t *tt_rng_global(void) {
    if (!tt_rng_ready) {
        tt_rng_ready = true;
        tt_rng_reseed(tt_rng_state);
    }
    return tt_rng_state;
}

static double tt_rng_random(int64_t *st) {
    uint32_t a = tt_mt_next(st) >> 5;
    uint32_t b = tt_mt_next(st) >> 6;
    return ((double)a * 67108864.0 + (double)b) * (1.0 / 9007199254740992.0);
}

static uint64_t tt_rng_bits(int64_t *st, int k) {
    if (k <= 32) return tt_mt_next(st) >> (32 - k);
    uint64_t low = tt_mt_next(st);
    uint64_t high = tt_mt_next(st) >> (64 - k);
    return low | (high << 32);
}

static bool tt_rng_takes(int64_t bits, int line) {
    if (bits < 0) tt_raise(TT_VALUE_ERROR, TT_PYTHON >= 314 ? "Cannot convert negative int" : "number of bits must be non-negative", line);
    return bits >= 0;
}

static int64_t tt_rng_getrandbits(int64_t *st, int64_t k, int line) {
    if (!tt_rng_takes(k, line)) return 0;
    if (k > 63) {
        tt_too_big(line);
        return 0;
    }
    return k ? (int64_t)tt_rng_bits(st, (int)k) : 0;
}

static int64_t tt_rng_below(int64_t *st, int64_t n) {
    int k = 64 - __builtin_clzll((unsigned long long)n);
    uint64_t r = tt_rng_bits(st, k);
    while (r >= (uint64_t)n) r = tt_rng_bits(st, k);
    return (int64_t)r;
}

static int64_t tt_rng_empty(const char *format, int64_t a, int64_t b, int64_t c, int line) {
    char msg[160];
    snprintf(msg, sizeof msg, format, (long long)a, (long long)b, (long long)c);
    tt_raise(TT_VALUE_ERROR, msg, line);
    return 0;
}

static int64_t tt_rng_randstop(int64_t *st, int64_t stop, int line) {
    if (stop > 0) return tt_rng_below(st, stop);
    tt_raise(TT_VALUE_ERROR, "empty range for randrange()", line);
    return 0;
}

static int64_t tt_rng_floor(int64_t a, int64_t b) {
    int64_t q = a / b;
    return (a % b != 0 && ((a < 0) != (b < 0))) ? q - 1 : q;
}

static int64_t tt_rng_randrange(int64_t *st, int64_t start, int64_t stop, int64_t step, int era, int line) {
    int64_t width, n, t, scaled, result;
    if (__builtin_sub_overflow(stop, start, &width)) {
        tt_too_big(line);
        return 0;
    }
    if (step == 1) {
        if (width > 0 && !__builtin_add_overflow(start, tt_rng_below(st, width), &result)) return result;
        if (width > 0) {
            tt_too_big(line);
            return 0;
        }
        const char *format = era > 0 ? "empty range in randrange(%lld, %lld)" : "empty range for randrange() (%lld, %lld, %lld)";
        return tt_rng_empty(format, start, stop, width, line);
    }
    if (step == 0) {
        tt_raise(TT_VALUE_ERROR, "zero step for randrange()", line);
        return 0;
    }
    if (__builtin_add_overflow(width, step > 0 ? step - 1 : step + 1, &t) || (t == INT64_MIN && step == -1)) {
        tt_too_big(line);
        return 0;
    }
    n = tt_rng_floor(t, step);
    if (n <= 0) {
        const char *format = era > 0 ? "empty range in randrange(%lld, %lld, %lld)" : "empty range for randrange()";
        return tt_rng_empty(format, start, stop, step, line);
    }
    if (__builtin_mul_overflow(step, tt_rng_below(st, n), &scaled) || __builtin_add_overflow(start, scaled, &result)) {
        tt_too_big(line);
        return 0;
    }
    return result;
}

static int64_t tt_rng_randint(int64_t *st, int64_t a, int64_t b, int era, int line) {
    int64_t stop;
    if (era > 1 && b < a) return tt_rng_empty("empty range in randint(%lld, %lld)", a, b, 0, line);
    if (__builtin_add_overflow(b, 1, &stop)) {
        tt_too_big(line);
        return 0;
    }
    return tt_rng_randrange(st, a, stop, 1, era, line);
}

static double tt_rng_uniform(int64_t *st, double a, double b) { return a + (b - a) * tt_rng_random(st); }

static double tt_rng_gauss(int64_t *st, double mu, double sigma) {
    double z;
    if (st[625]) {
        memcpy(&z, &st[626], sizeof z);
        st[625] = 0;
    } else {
        double x2pi = tt_rng_random(st) * 6.283185307179586;
        double g2rad = sqrt(-2.0 * log(1.0 - tt_rng_random(st)));
        double next = sin(x2pi) * g2rad;
        z = cos(x2pi) * g2rad;
        memcpy(&st[626], &next, sizeof next);
        st[625] = 1;
    }
    return mu + z * sigma;
}

static void tt_rng_sample_pool(int64_t *st, int64_t n, int64_t k, int64_t *out) {
    int64_t *pool = tt_alloc((size_t)tt_size(0, n + 1, sizeof(int64_t)));
    for (int64_t i = 0; i < n; i++) pool[i] = i;
    for (int64_t i = 0; i < k; i++) {
        int64_t j = tt_rng_below(st, n - i);
        out[i] = pool[j];
        pool[j] = pool[n - i - 1];
    }
    tt_free(pool);
}

static void tt_rng_sample_set(int64_t *st, int64_t n, int64_t k, int64_t *out) {
    int64_t cap = 8;
    while (cap < k * 2 + 2) cap *= 2;
    int64_t *seen = tt_alloc((size_t)tt_size(0, cap, sizeof(int64_t)));
    for (int64_t i = 0; i < cap; i++) seen[i] = -1;
    for (int64_t i = 0; i < k; i++) {
        int64_t j = tt_rng_below(st, n);
        for (;;) {
            int64_t h = (int64_t)((((uint64_t)j * 0x9E3779B97F4A7C15ULL) >> 20) & (uint64_t)(cap - 1));
            while (seen[h] >= 0 && seen[h] != j) h = (h + 1) & (cap - 1);
            if (seen[h] < 0) {
                seen[h] = j;
                break;
            }
            j = tt_rng_below(st, n);
        }
        out[i] = j;
    }
    tt_free(seen);
}

static void tt_rng_sample(int64_t *st, int64_t n, int64_t k, int64_t *out) {
    int64_t setsize = 21;
    if (k > 5) setsize += (int64_t)ldexp(1.0, 2 * (int)ceil(log((double)k * 3.0) / log(4.0)));
    if (n <= setsize) tt_rng_sample_pool(st, n, k, out);
    else tt_rng_sample_set(st, n, k, out);
}

static int64_t tt_rng_choose(int64_t *st, int64_t n, int line) {
    if (n > 0) return tt_rng_below(st, n);
    tt_raise(TT_INDEX_ERROR, "Cannot choose from an empty sequence", line);
    return 0;
}

static double tt_rng_normalvariate(int64_t *st, double mu, double sigma) {
    double magic = 4.0 * exp(-0.5) / sqrt(2.0), z;
    for (;;) {
        double u1 = tt_rng_random(st);
        double u2 = 1.0 - tt_rng_random(st);
        z = magic * (u1 - 0.5) / u2;
        if (z * z / 4.0 <= -log(u2)) break;
    }
    return mu + z * sigma;
}

static double tt_rng_expovariate(int64_t *st, double lambd, int era, int line) {
    double u = tt_rng_random(st);
    if (lambd == 0.0) {
        tt_raise(TT_ZERO_DIVISION_ERROR, era > 1 ? "division by zero" : "float division by zero", line);
        return 0.0;
    }
    return -log(1.0 - u) / lambd;
}

static double tt_rng_sloped(int64_t *st, double low, double high, double c) {
    double u = tt_rng_random(st), spare;
    if (u > c) {
        u = 1.0 - u;
        c = 1.0 - c;
        spare = low;
        low = high;
        high = spare;
    }
    return low + (high - low) * sqrt(u * c);
}

static double tt_rng_triangular(int64_t *st, double low, double high, double mode) {
    bool flat = high - low == 0.0;
    double drawn = tt_rng_sloped(st, low, high, flat ? 0.5 : (mode - low) / (high - low));
    return flat ? low : drawn;
}

static double tt_rng_gamma_small(int64_t *st, double alpha) {
    double e = 2.718281828459045, b = (e + alpha) / e;
    for (;;) {
        double u = tt_rng_random(st), p = b * u, x;
        x = p <= 1.0 ? pow(p, 1.0 / alpha) : -log((b - p) / alpha);
        double u1 = tt_rng_random(st);
        if (p > 1.0 ? u1 <= pow(x, alpha - 1.0) : u1 <= exp(-x)) return x;
    }
}

static double tt_rng_gamma_large(int64_t *st, double alpha) {
    double ainv = sqrt(2.0 * alpha - 1.0), bbb = alpha - log(4.0), ccc = alpha + ainv;
    for (;;) {
        double u1 = tt_rng_random(st);
        if (!(1e-7 < u1 && u1 < 0.9999999)) continue;
        double u2 = 1.0 - tt_rng_random(st);
        double v = log(u1 / (1.0 - u1)) / ainv;
        double x = alpha * exp(v);
        double z = u1 * u1 * u2;
        double r = bbb + ccc * v - x;
        if (r + (1.0 + log(4.5)) - 4.5 * z >= 0.0 || r >= log(z)) return x;
    }
}

static double tt_rng_gammavariate(int64_t *st, double alpha, double beta, int line) {
    if (alpha <= 0.0 || beta <= 0.0) {
        tt_raise(TT_VALUE_ERROR, "gammavariate: alpha and beta must be > 0.0", line);
        return 0.0;
    }
    if (alpha > 1.0) return tt_rng_gamma_large(st, alpha) * beta;
    if (alpha == 1.0) return -log(1.0 - tt_rng_random(st)) * beta;
    return tt_rng_gamma_small(st, alpha) * beta;
}

static double tt_rng_betavariate(int64_t *st, double alpha, double beta, int line) {
    if (alpha <= 0.0) return tt_rng_gammavariate(st, alpha, 1.0, line);
    double y = tt_rng_gammavariate(st, alpha, 1.0, line);
    if (y == 0.0) return 0.0;
    double other = tt_rng_gammavariate(st, beta, 1.0, line);
    return y / (y + other);
}

static tt_bytes tt_rng_randbytes(int64_t *st, int64_t n, int line) {
    if (!tt_rng_takes(n, line)) return tt_no_str();
    tt_bytes r = tt_str_try(n, n, line);
    for (int64_t i = 0; i < r.len; i += 4) {
        int64_t left = n - i;
        uint32_t word = tt_mt_next(st);
        if (left < 4) word >>= 32 - 8 * (int)left;
        for (int64_t j = 0; j < (left < 4 ? left : 4); j++) r.ptr[i + j] = (char)((word >> (8 * j)) & 0xff);
    }
    return r;
}
