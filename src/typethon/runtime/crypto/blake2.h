typedef struct {
    uint64_t h[8], t[2];
    unsigned char buf[128];
    size_t fill, out;
} tt_b2_state;

static const unsigned char tt_b2_sigma[10][16] = {
    {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15}, {14, 10, 4, 8, 9, 15, 13, 6, 1, 12, 0, 2, 11, 7, 5, 3},
    {11, 8, 12, 0, 5, 2, 15, 13, 10, 14, 3, 6, 7, 1, 9, 4}, {7, 9, 3, 1, 13, 12, 11, 14, 2, 6, 5, 10, 4, 0, 15, 8},
    {9, 0, 5, 7, 2, 4, 10, 15, 14, 1, 11, 12, 6, 8, 3, 13}, {2, 12, 6, 10, 0, 11, 8, 3, 4, 13, 7, 5, 15, 14, 1, 9},
    {12, 5, 1, 15, 14, 13, 4, 10, 0, 7, 6, 3, 9, 2, 8, 11}, {13, 11, 7, 14, 12, 1, 3, 9, 5, 0, 15, 4, 8, 6, 2, 10},
    {6, 15, 14, 9, 11, 3, 0, 8, 12, 2, 13, 7, 1, 4, 10, 5}, {10, 2, 8, 4, 7, 6, 1, 5, 15, 11, 9, 14, 3, 12, 13, 0}};

static uint64_t tt_b2_rotr(uint64_t x, int n) { return (x >> n) | (x << (64 - n)); }

static uint64_t tt_b2_load(const unsigned char *p) {
    uint64_t x = 0;
    for (int i = 7; i >= 0; i--) x = (x << 8) | p[i];
    return x;
}

static void tt_b2_store(unsigned char *p, uint64_t x) {
    for (int i = 0; i < 8; i++) p[i] = (unsigned char)(x >> (8 * i));
}

static void tt_b2_g(uint64_t *v, int a, int b, int c, int d, uint64_t x, uint64_t y) {
    v[a] = v[a] + v[b] + x;
    v[d] = tt_b2_rotr(v[d] ^ v[a], 32);
    v[c] = v[c] + v[d];
    v[b] = tt_b2_rotr(v[b] ^ v[c], 24);
    v[a] = v[a] + v[b] + y;
    v[d] = tt_b2_rotr(v[d] ^ v[a], 16);
    v[c] = v[c] + v[d];
    v[b] = tt_b2_rotr(v[b] ^ v[c], 63);
}

static void tt_b2_compress(tt_b2_state *s, const unsigned char *block, bool last) {
    uint64_t m[16], v[16];
    for (int i = 0; i < 16; i++) m[i] = tt_b2_load(block + 8 * i);
    memcpy(v, s->h, sizeof s->h);
    memcpy(v + 8, tt_b2_iv, sizeof tt_b2_iv);
    v[12] ^= s->t[0];
    v[13] ^= s->t[1];
    if (last) v[14] = ~v[14];
    for (int r = 0; r < 12; r++) {
        const unsigned char *k = tt_b2_sigma[r % 10];
        tt_b2_g(v, 0, 4, 8, 12, m[k[0]], m[k[1]]);
        tt_b2_g(v, 1, 5, 9, 13, m[k[2]], m[k[3]]);
        tt_b2_g(v, 2, 6, 10, 14, m[k[4]], m[k[5]]);
        tt_b2_g(v, 3, 7, 11, 15, m[k[6]], m[k[7]]);
        tt_b2_g(v, 0, 5, 10, 15, m[k[8]], m[k[9]]);
        tt_b2_g(v, 1, 6, 11, 12, m[k[10]], m[k[11]]);
        tt_b2_g(v, 2, 7, 8, 13, m[k[12]], m[k[13]]);
        tt_b2_g(v, 3, 4, 9, 14, m[k[14]], m[k[15]]);
    }
    for (int i = 0; i < 8; i++) s->h[i] ^= v[i] ^ v[i + 8];
}

static void tt_b2_init(tt_b2_state *s, size_t out) {
    memcpy(s->h, tt_b2_iv, sizeof s->h);
    s->h[0] ^= UINT64_C(0x01010000) ^ (uint64_t)out;
    s->t[0] = 0;
    s->t[1] = 0;
    s->fill = 0;
    s->out = out;
}

static void tt_b2_count(tt_b2_state *s, size_t n) {
    s->t[0] += (uint64_t)n;
    if (s->t[0] < (uint64_t)n) s->t[1]++;
}

static void tt_b2_update(tt_b2_state *s, const unsigned char *in, size_t n) {
    while (n > 0) {
        if (s->fill == 128) {
            tt_b2_count(s, 128);
            tt_b2_compress(s, s->buf, false);
            s->fill = 0;
        }
        size_t take = 128 - s->fill < n ? 128 - s->fill : n;
        memcpy(s->buf + s->fill, in, take);
        s->fill += take;
        in += take;
        n -= take;
    }
}

static void tt_b2_final(tt_b2_state *s, unsigned char *out) {
    unsigned char full[64];
    tt_b2_count(s, s->fill);
    memset(s->buf + s->fill, 0, 128 - s->fill);
    tt_b2_compress(s, s->buf, true);
    for (int i = 0; i < 8; i++) tt_b2_store(full + 8 * i, s->h[i]);
    memcpy(out, full, s->out);
}
