static uint64_t tt_mix(uint64_t x) {
    x ^= x >> 30;
    x *= 0xbf58476d1ce4e5b9ULL;
    x ^= x >> 27;
    x *= 0x94d049bb133111ebULL;
    return x ^ (x >> 31);
}

static uint64_t tt_hash_key[2];

static bool tt_hash_chosen(void) {
    const char *given = getenv("PYTHONHASHSEED");
    if (!given || !tt_isdigit(*given)) return false;
    char *end;
    unsigned long seed = strtoul(given, &end, 10);
    if (*end || seed > UINT32_MAX) return false;
    unsigned char key[sizeof tt_hash_key] = {0};
    uint32_t x = (uint32_t)seed;
    for (size_t i = 0; seed && i < sizeof key; i++) {
        x = x * 214013U + 2531011U;
        key[i] = (unsigned char)(x >> 16);
    }
    memcpy(tt_hash_key, key, sizeof key);
    return true;
}

__attribute__((constructor)) static void tt_hash_seed(void) {
    if (tt_hash_chosen() || tt_entropy(tt_hash_key, sizeof tt_hash_key)) return;
    tt_panic("the system gave no random bytes to seed hashes", 0);
}

typedef struct {
    uint64_t a, b, c, d;
} tt_sip;

static uint64_t tt_rotl64(uint64_t x, int n) { return (x << n) | (x >> (64 - n)); }

static void tt_sip_round(tt_sip *s) {
    s->a += s->b;
    s->c += s->d;
    s->b = tt_rotl64(s->b, 13) ^ s->a;
    s->d = tt_rotl64(s->d, 16) ^ s->c;
    s->a = tt_rotl64(s->a, 32);
    s->c += s->b;
    s->a += s->d;
    s->b = tt_rotl64(s->b, 17) ^ s->c;
    s->d = tt_rotl64(s->d, 21) ^ s->a;
    s->c = tt_rotl64(s->c, 32);
}

static void tt_sip_word(tt_sip *s, uint64_t word) {
    s->d ^= word;
    tt_sip_round(s);
    s->a ^= word;
}

static uint64_t tt_sip_tail(const char *p, int64_t n) {
    const unsigned char *u = (const void *)p;
    if (n >= 4) {
        uint32_t low, high;
        memcpy(&low, u, sizeof low);
        memcpy(&high, u + n - 4, sizeof high);
        return low | (uint64_t)high << (8 * (n - 4));
    }
    return n ? u[0] | (uint64_t)u[n / 2] << (8 * (n / 2)) | (uint64_t)u[n - 1] << (8 * (n - 1)) : 0;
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
    if (k->len == 0) return 0;
    tt_sip s = {tt_hash_key[0] ^ 0x736f6d6570736575ULL, tt_hash_key[1] ^ 0x646f72616e646f6dULL,
                tt_hash_key[0] ^ 0x6c7967656e657261ULL, tt_hash_key[1] ^ 0x7465646279746573ULL};
    const char *p = k->ptr;
    int64_t left = k->len;
    for (; left >= 8; left -= 8, p += 8) tt_sip_word(&s, tt_swar_load(p));
    tt_sip_word(&s, tt_sip_tail(p, left) | (uint64_t)k->len << 56);
    s.c ^= 0xff;
    for (int i = 0; i < 3; i++) tt_sip_round(&s);
    uint64_t h = s.a ^ s.b ^ s.c ^ s.d;
    return h == UINT64_MAX ? UINT64_MAX - 1 : h;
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
