static uint64_t tt_mix(uint64_t x) {
    x ^= x >> 30;
    x *= 0xbf58476d1ce4e5b9ULL;
    x ^= x >> 27;
    x *= 0x94d049bb133111ebULL;
    return x ^ (x >> 31);
}

static int64_t tt_pyhash_int(int64_t v) {
    uint64_t a = v < 0 ? -(uint64_t)v : (uint64_t)v;
    int64_t h = (int64_t)(a % 2305843009213693951ULL);
    if (v < 0) h = -h;
    return h == -1 ? -2 : h;
}

static uint64_t tt_hash_int(int64_t *k) { return tt_mix((uint64_t)tt_pyhash_int(*k)); }
static uint64_t tt_hash_bool(bool *k) { return tt_mix((uint64_t)*k); }

static uint64_t tt_hash_str(tt_str *k) {
    uint64_t h = 0xcbf29ce484222325ULL;
    for (int64_t i = 0; i < k->len; i++) h = (h ^ (unsigned char)k->ptr[i]) * 0x100000001b3ULL;
    return tt_mix(h);
}

static bool tt_eq_int(int64_t *a, int64_t *b) { return *a == *b; }
static bool tt_eq_bool(bool *a, bool *b) { return *a == *b; }
static bool tt_eq_str(tt_str *a, tt_str *b) { return tt_str_eq(a, b); }
static bool tt_eq_float(double *a, double *b) { return *a == *b; }

typedef enum { TT_LT, TT_LE, TT_GT, TT_GE } tt_op;

static int tt_sign(int64_t a, int64_t b) { return (a > b) - (a < b); }
static bool tt_order(int c, tt_op op) {
    return op == TT_LT ? c < 0 : op == TT_LE ? c <= 0 : op == TT_GT ? c > 0 : c >= 0;
}
static bool tt_cmp_int(int64_t *a, int64_t *b, tt_op op) { return tt_order(tt_sign(*a, *b), op); }
static bool tt_cmp_bool(bool *a, bool *b, tt_op op) { return tt_order(tt_sign(*a, *b), op); }
static bool tt_cmp_str(tt_str *a, tt_str *b, tt_op op) { return tt_order(tt_str_cmp(a, b), op); }
static bool tt_cmp_float(double *a, double *b, tt_op op) {
    return op == TT_LT ? *a < *b : op == TT_LE ? *a <= *b : op == TT_GT ? *a > *b : *a >= *b;
}

#define TT_EACH_LIVE(s, j) for (int64_t j = 0; j < (s)->keys.len; j++) if ((s)->live[j] == 1)
