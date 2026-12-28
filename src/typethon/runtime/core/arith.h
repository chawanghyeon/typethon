#define TT_TOO_BIG "integer result does not fit in 64 bits"

static void tt_too_big(int line) { tt_raise(TT_OVERFLOW_ERROR, TT_TOO_BIG, line); }

static bool tt_fits_add(int64_t a, int64_t b) {
    int64_t r;
    return !__builtin_add_overflow(a, b, &r);
}

static bool tt_fits_sub(int64_t a, int64_t b) {
    int64_t r;
    return !__builtin_sub_overflow(a, b, &r);
}

static bool tt_fits_mult(int64_t a, int64_t b) {
    int64_t r;
    return !__builtin_mul_overflow(a, b, &r);
}

static bool tt_fits_floordiv(int64_t a, int64_t b) { return a != INT64_MIN || b != -1; }

static bool tt_fits_pow(int64_t a, int64_t b) {
    int64_t r = 1;
    if (a == 0 || a == 1 || a == -1) return true;
    for (; b; b >>= 1) {
        if ((b & 1) && __builtin_mul_overflow(r, a, &r)) return false;
        if (b > 1 && __builtin_mul_overflow(a, a, &a)) return false;
    }
    return true;
}

static int64_t tt_pow_int(int64_t a, int64_t b) {
    uint64_t r = 1, x = (uint64_t)a;
    for (; b; b >>= 1, x *= x)
        if (b & 1) r *= x;
    return (int64_t)r;
}

static bool tt_fits_usub(int64_t a) { return a != INT64_MIN; }

static bool tt_fits_lshift(int64_t a, int64_t n) { return a == 0 || (n < 64 && ((int64_t)((uint64_t)a << n) >> n) == a); }

static bool tt_in_range(int64_t x, int64_t start, int64_t stop, int64_t step, int line) {
    if (step == 0) tt_raise(TT_VALUE_ERROR, "range() arg 3 must not be zero", line);
    if (step == 0 || (step > 0 ? x < start || x >= stop : x > start || x <= stop)) return false;
    if (step > 0) return ((uint64_t)x - (uint64_t)start) % (uint64_t)step == 0;
    return ((uint64_t)start - (uint64_t)x) % (0 - (uint64_t)step) == 0;
}

static int64_t tt_range_len(int64_t start, int64_t stop, int64_t step) {
    uint64_t n = 0;
    if (step > 0 && start < stop) n = ((uint64_t)stop - (uint64_t)start - 1) / (uint64_t)step + 1;
    if (step < 0 && start > stop) n = ((uint64_t)start - (uint64_t)stop - 1) / (0 - (uint64_t)step) + 1;
    return n > (uint64_t)INT64_MAX ? INT64_MAX : (int64_t)n;
}

static int64_t tt_range_at(int64_t start, int64_t step, int64_t k) {
    return (int64_t)((uint64_t)start + (uint64_t)k * (uint64_t)step);
}

static int64_t tt_floordiv(int64_t a, int64_t b) {
    if (b == -1) return -a;
    int64_t q = a / b;
    if ((a % b != 0) && ((a < 0) != (b < 0))) q--;
    return q;
}

static int64_t tt_mod(int64_t a, int64_t b) {
    if (b == -1) return 0;
    int64_t r = a % b;
    if (r != 0 && ((r < 0) != (b < 0))) r += b;
    return r;
}

static int64_t tt_lshift(int64_t a, int64_t n) { return n >= 64 ? 0 : (int64_t)((uint64_t)a << n); }

static int64_t tt_rshift(int64_t a, int64_t n) { return n >= 64 ? (a < 0 ? -1 : 0) : a >> n; }

static int tt_cmp_if(int64_t i, double d) {
    if (isnan(d)) return 2;
    double f = (double)i;
    if (f < d) return -1;
    if (f > d) return 1;
    if (d >= 9223372036854775808.0) return -1;
    int64_t di = (int64_t)d;
    return (i > di) - (i < di);
}

static int tt_cmp_fi(double d, int64_t i) {
    int c = tt_cmp_if(i, d);
    return c == 2 ? 2 : -c;
}

static int tt_near_int(double x) {
    if (isnan(x)) return 0;
    return x >= INT32_MAX ? INT32_MAX : x <= INT32_MIN ? INT32_MIN : (int)x;
}

static bool tt_seconds_refused(double seconds, const char *negative, int line) {
    if (seconds >= 0 && seconds < 0x1p63 / 1e9) return false;
    if (isnan(seconds)) tt_raise(TT_VALUE_ERROR, "Invalid value NaN (not a number)", line);
    else if (fabs(seconds) < 0x1p63 / 1e9) tt_raise(TT_VALUE_ERROR, negative, line);
    else tt_raise_said(TT_OVERFLOW_ERROR, line, "timestamp out of range for %s", TT_PYTHON < 313 ? "platform time_t" : "C PyTime_t");
    return true;
}

static double tt_fmod(double a, double b) {
    double r = fmod(a, b);
    if (r == 0.0) return copysign(0.0, b);
    return (r < 0.0) != (b < 0.0) ? r + b : r;
}

static double tt_ffloordiv(double a, double b) {
    if (b == 0.0) return floor(a / b);
    double r = fmod(a, b);
    double div = (a - r) / b;
    if (r != 0.0 && (r < 0.0) != (b < 0.0)) div -= 1.0;
    if (div == 0.0) return copysign(0.0, a / b);
    double q = floor(div);
    return div - q > 0.5 ? q + 1.0 : q;
}

static double tt_true_div(int64_t a, int64_t b) {
    uint64_t x = a < 0 ? 0 - (uint64_t)a : (uint64_t)a;
    uint64_t y = b < 0 ? 0 - (uint64_t)b : (uint64_t)b;
    bool negative = (a < 0) != (b < 0);
    if ((x < (UINT64_C(1) << 53) && y < (UINT64_C(1) << 53)) || x == 0 || y == 0) return (double)a / (double)b;
    int shift = 55 - (64 - __builtin_clzll(x)) + (64 - __builtin_clzll(y));
    if (shift < 0) shift = 0;
    unsigned __int128 n = (unsigned __int128)x << shift;
    uint64_t q = (uint64_t)(n / y) | (uint64_t)(n % y != 0);
    double r = ldexp((double)q, -shift);
    return negative ? -r : r;
}

static int64_t tt_float_to_int(double x, int line) {
    if (isnan(x)) tt_raise(TT_VALUE_ERROR, "cannot convert float NaN to integer", line);
    else if (isinf(x)) tt_raise(TT_OVERFLOW_ERROR, "cannot convert float infinity to integer", line);
    else if (!(x >= -0x1p63 && x < 0x1p63)) tt_too_big(line);
    else return (int64_t)x;
    return 0;
}

static int64_t tt_abs_int(int64_t x) { return x < 0 ? -x : x; }

static uint64_t tt_ten_to(int64_t n) {
    uint64_t power = 1;
    for (uint64_t base = 10; n > 0; n >>= 1, base *= base)
        if (n & 1) power *= base;
    return power;
}

static bool tt_in_units(double ax, int64_t digits, uint64_t *units) {
    if (digits < 0 || digits > 19 || !(ax < 1e18)) return false;
    uint64_t bits;
    memcpy(&bits, &ax, sizeof bits);
    int64_t power = (int64_t)(bits >> 52), shift = 1075 - (power ? power : 1);
    unsigned __int128 whole = (bits & ((1ULL << 52) - 1)) | (uint64_t)(power != 0) << 52;
    whole *= tt_ten_to(digits);
    if (shift <= 0) whole <<= -shift;
    else if (shift >= 128) whole = 0;
    else {
        unsigned __int128 half = (unsigned __int128)1 << (shift - 1), rest = whole & (2 * half - 1);
        whole >>= shift;
        whole += rest > half || (rest == half && (whole & 1));
    }
    *units = (uint64_t)whole;
    return whole < 1000000000000000000ULL;
}

static double tt_text_float(const char *text) {
    char *end;
    double r = strtod(text, &end);
    const char *dot = strchr(text, '.');
    if (!*end || !dot) return r;
    const char *point = localeconv()->decimal_point;
    size_t head = (size_t)(dot - text), wide = strlen(point), rest = strlen(dot);
    char *local = tt_alloc((size_t)tt_size(0, (int64_t)(head + wide + rest), 1));
    memcpy(local, text, head);
    memcpy(local + head, point, wide);
    memcpy(local + head + wide, dot + 1, rest);
    r = strtod(local, NULL);
    tt_free(local);
    return r;
}

static int tt_plain_point(char *text, int n) {
    if (strchr(text, '.')) return n;
    const struct lconv *shown = localeconv();
    size_t wide = strlen(shown->decimal_point);
    char *at = strstr(text, shown->decimal_point);
    if (!at) return n;
    *at = '.';
    memmove(at + 1, at + wide, strlen(at + wide) + 1);
    return n - (int)wide + 1;
}

static double tt_round_digits(double x, int64_t n, int line) {
    if (!isfinite(x) || x == 0 || n > 400) return x;
    uint64_t units;
    if (tt_in_units(fabs(x), n, &units) && units < 1ULL << 53) return copysign((double)units / (double)tt_ten_to(n), x);
    char exact[64];
    tt_plain_point(exact, snprintf(exact, sizeof exact, "%.40e", x));
    char *digits = exact + (x < 0), *e = strchr(exact, 'e');
    int64_t kept = atoi(e + 1) + 1 + (n < -400 ? -400 : n);
    if (kept >= 17) return x;
    if (kept < 0 || (kept == 0 && (digits[0] < '5' || (digits[0] == '5' && strspn(digits + 2, "0") == (size_t)(e - digits - 2)))))
        return copysign(0.0, x);
    char buf[64];
    if (kept == 0) snprintf(buf, sizeof buf, "%se%d", x < 0 ? "-1" : "1", atoi(e + 1) + 1);
    else tt_plain_point(buf, snprintf(buf, sizeof buf, "%.*e", (int)kept - 1, x));
    double r = tt_text_float(buf);
    if (isinf(r)) tt_raise(TT_OVERFLOW_ERROR, "rounded value too large to represent", line);
    return r;
}

static uint64_t tt_magnitude(int64_t v) { return v < 0 ? 0 - (uint64_t)v : (uint64_t)v; }

static int64_t tt_round_int(int64_t x, int64_t n, int line) {
    if (n >= 0 || n < -19) return n >= 0 ? x : 0;
    uint64_t unit = 1, whole = tt_magnitude(x);
    for (; n < 0; n++) unit *= 10;
    uint64_t rest = whole % unit, half = unit / 2, down = whole - rest;
    bool up = rest > half || (rest == half && (whole / unit) % 2 == 1);
    uint64_t r = up ? down + unit : down;
    if (r > INT64_MAX) {
        tt_too_big(line);
        return 0;
    }
    return x < 0 ? -(int64_t)r : (int64_t)r;
}
