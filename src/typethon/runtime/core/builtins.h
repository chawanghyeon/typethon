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

static void tt_repr_args(tt_str *text, tt_str *form) {
    bool whole = form->len == 1, one = form->len > 2;
    if (whole) tt_out_put(text->ptr, (size_t)text->len);
    if (whole) return;
    if (one) tt_out_put(form->ptr, (size_t)form->len - (form->ptr[form->len - 2] == ',' ? 2 : 1));
    else tt_out_char('(');
    if (!form->len) tt_repr_str(text);
    tt_out_char(')');
}

static void tt_key_error_str(tt_str *k, int line);

#define TT_INLINE inline __attribute__((always_inline))

enum { TT_SORT_BLOCK = 16, TT_RADIX_LEAST = 256, TT_LEAD_BYTES = 8 };

typedef struct {
    uint64_t lead;
    int64_t at;
} tt_ranked;

typedef struct {
    void *list;
    int level;
    bool desc;
} tt_order_of;

static void tt_spread_by(const tt_ranked *from, tt_ranked *to, int64_t n, int shift, int64_t starts[256]) {
    int64_t at = 0;
    for (int b = 0; b < 256; b++) {
        int64_t held = starts[b];
        starts[b] = at;
        at += held;
    }
    for (int64_t i = 0; i < n; i++) to[starts[from[i].lead >> shift & 0xff]++] = from[i];
}

static int64_t tt_lead_end(const tt_ranked *x, int64_t from, int64_t n) {
    int64_t end = from + 1;
    while (end < n && x[end].lead == x[from].lead) end++;
    return end;
}

static bool tt_order_by_lead(tt_ranked *x, int64_t n) {
    if (n < TT_RADIX_LEAST) return false;
    int64_t counts[TT_LEAD_BYTES][256] = {{0}};
    bool sorted = true;
    for (int64_t i = 0; i < n; i++) {
        sorted &= i == 0 || x[i - 1].lead <= x[i].lead;
        for (int b = 0; b < TT_LEAD_BYTES; b++) counts[b][x[i].lead >> 8 * b & 0xff]++;
    }
    int steps = 0;
    bool spread[TT_LEAD_BYTES];
    for (int b = 0; b < TT_LEAD_BYTES; b++) steps += spread[b] = counts[b][x[0].lead >> 8 * b & 0xff] != n;
    if (sorted || n >> (steps + 4) == 0) return false;
    tt_ranked *room = tt_alloc((size_t)tt_size(0, n, sizeof(tt_ranked))), *from = x, *to = room;
    for (int b = 0; b < TT_LEAD_BYTES; b++) {
        if (!spread[b]) continue;
        tt_spread_by(from, to, n, 8 * b, counts[b]);
        tt_ranked *made = to;
        to = from;
        from = made;
    }
    if (from != x) memcpy(x, from, sizeof(tt_ranked) * (size_t)n);
    tt_free(room);
    return true;
}

static uint64_t tt_lead_int(int64_t x) { return (uint64_t)x ^ (UINT64_C(1) << 63); }

static uint64_t tt_lead_float(double x) {
    uint64_t bits;
    double same = x + 0.0;
    memcpy(&bits, &same, sizeof bits);
    return bits >> 63 ? ~bits : bits | (UINT64_C(1) << 63);
}

static uint64_t tt_lead_str(const tt_str *s) {
    char head[8] = {0};
    if (s->len < 8) memcpy(head, s->ptr, (size_t)s->len);
    return __builtin_bswap64(tt_swar_load(s->len < 8 ? head : s->ptr));
}
