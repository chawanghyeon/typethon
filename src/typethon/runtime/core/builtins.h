#define TT_NOT_C_INT "Python int too large to convert to C int"

static tt_str tt_encode_char(int64_t c, int line);

static tt_str tt_chr(int64_t c, bool c_int, int line) {
    if (c_int && (c < INT32_MIN || c > INT32_MAX)) tt_raise(TT_OVERFLOW_ERROR, TT_NOT_C_INT, line);
    else if (c < 0 || c > 0x10FFFF) tt_raise(TT_VALUE_ERROR, "chr() arg not in range(0x110000)", line);
    else return tt_encode_char(c, line);
    return tt_no_str();
}

static tt_str tt_encode_char(int64_t c, int line) {
    if (c >= 0xD800 && c <= 0xDFFF) {
        tt_raise(TT_VALUE_ERROR, "a surrogate cannot be a character of a UTF-8 string", line);
        return tt_no_str();
    }
    char b[4];
    int64_t n = c < 0x80 ? 1 : c < 0x800 ? 2 : c < 0x10000 ? 3 : 4;
    b[0] = (char)(n == 1 ? c : (0xF00 >> n & 0xF0) | (c >> (6 * (n - 1))));
    for (int64_t k = 1; k < n; k++) b[k] = (char)(0x80 | ((c >> (6 * (n - 1 - k))) & 0x3F));
    return tt_str_new(b, n);
}

static int64_t tt_ord_of(int64_t n, int line) {
    char msg[96];
    snprintf(msg, sizeof msg, "ord() expected a character, but string of length %lld found", (long long)n);
    tt_raise(TT_TYPE_ERROR, msg, line);
    return 0;
}

static int64_t tt_ord(tt_str *s, int line) {
    int64_t n = tt_str_len(s), w;
    return n == 1 ? tt_char_at(s, 0, &w) : tt_ord_of(n, line);
}

static bool tt_lt_int(int64_t *a, int64_t *b) { return *a < *b; }
static bool tt_lt_float(double *a, double *b) { return *a < *b; }
static bool tt_lt_str(tt_str *a, tt_str *b) { return tt_str_cmp(a, b) < 0; }
static tt_str tt_min_str(tt_str *a, tt_str *b) { return tt_copy_str(tt_lt_str(b, a) ? b : a); }
static tt_str tt_max_str(tt_str *a, tt_str *b) { return tt_copy_str(tt_lt_str(a, b) ? b : a); }
static int64_t tt_min_int(int64_t a, int64_t b) { return tt_lt_int(&b, &a) ? b : a; }
static int64_t tt_max_int(int64_t a, int64_t b) { return tt_lt_int(&a, &b) ? b : a; }
static double tt_min_float(double a, double b) { return tt_lt_float(&b, &a) ? b : a; }
static double tt_max_float(double a, double b) { return tt_lt_float(&a, &b) ? b : a; }

static void tt_repr_str(tt_str *s);
static void tt_key_error_str(tt_str *k, int line);
