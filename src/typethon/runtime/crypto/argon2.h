typedef struct {
    uint64_t h[8], t[2];
    unsigned char buf[128];
    size_t fill, out;
} tt_b2_state;

typedef struct {
    uint64_t v[128];
} tt_a2_block;

typedef struct {
    tt_a2_block *mem;
    uint64_t lanes, q, seg, blocks, passes;
    int kind, version;
} tt_a2_job;

static const unsigned char tt_b2_sigma[10][16] = {
    {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15}, {14, 10, 4, 8, 9, 15, 13, 6, 1, 12, 0, 2, 11, 7, 5, 3},
    {11, 8, 12, 0, 5, 2, 15, 13, 10, 14, 3, 6, 7, 1, 9, 4}, {7, 9, 3, 1, 13, 12, 11, 14, 2, 6, 5, 10, 4, 0, 15, 8},
    {9, 0, 5, 7, 2, 4, 10, 15, 14, 1, 11, 12, 6, 8, 3, 13}, {2, 12, 6, 10, 0, 11, 8, 3, 4, 13, 7, 5, 15, 14, 1, 9},
    {12, 5, 1, 15, 14, 13, 4, 10, 0, 7, 6, 3, 9, 2, 8, 11}, {13, 11, 7, 14, 12, 1, 3, 9, 5, 0, 15, 4, 8, 6, 2, 10},
    {6, 15, 14, 9, 11, 3, 0, 8, 12, 2, 13, 7, 1, 4, 10, 5}, {10, 2, 8, 4, 7, 6, 1, 5, 15, 11, 9, 14, 3, 12, 13, 0}};

static void tt_a2_wipe(void *p, size_t n) {
    volatile unsigned char *q = p;
    while (n--) *q++ = 0;
}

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

static void tt_b2_u32(tt_b2_state *s, uint64_t x) {
    unsigned char b[4];
    for (int i = 0; i < 4; i++) b[i] = (unsigned char)(x >> (8 * i));
    tt_b2_update(s, b, 4);
}

static void tt_b2_part(tt_b2_state *s, const tt_bytes *x) {
    tt_b2_u32(s, (uint64_t)x->len);
    if (x->len > 0) tt_b2_update(s, (const unsigned char *)x->ptr, (size_t)x->len);
}

static void tt_a2_hprime(unsigned char *out, size_t len, const unsigned char *in, size_t n) {
    tt_b2_state s;
    unsigned char v[64];
    size_t done = 32;
    tt_b2_init(&s, len <= 64 ? len : 64);
    tt_b2_u32(&s, len);
    tt_b2_update(&s, in, n);
    if (len <= 64) {
        tt_b2_final(&s, out);
        return;
    }
    tt_b2_final(&s, v);
    memcpy(out, v, 32);
    while (len - done > 64) {
        tt_b2_init(&s, 64);
        tt_b2_update(&s, v, 64);
        tt_b2_final(&s, v);
        memcpy(out + done, v, 32);
        done += 32;
    }
    tt_b2_init(&s, len - done);
    tt_b2_update(&s, v, 64);
    tt_b2_final(&s, out + done);
}

static uint64_t tt_a2_mul(uint64_t x, uint64_t y) {
    return x + y + 2 * (x & UINT64_C(0xffffffff)) * (y & UINT64_C(0xffffffff));
}

static void tt_a2_g(uint64_t *v, int a, int b, int c, int d) {
    v[a] = tt_a2_mul(v[a], v[b]);
    v[d] = tt_b2_rotr(v[d] ^ v[a], 32);
    v[c] = tt_a2_mul(v[c], v[d]);
    v[b] = tt_b2_rotr(v[b] ^ v[c], 24);
    v[a] = tt_a2_mul(v[a], v[b]);
    v[d] = tt_b2_rotr(v[d] ^ v[a], 16);
    v[c] = tt_a2_mul(v[c], v[d]);
    v[b] = tt_b2_rotr(v[b] ^ v[c], 63);
}

static void tt_a2_round(uint64_t *v, const int *at) {
    uint64_t t[16];
    for (int i = 0; i < 16; i++) t[i] = v[at[i]];
    tt_a2_g(t, 0, 4, 8, 12);
    tt_a2_g(t, 1, 5, 9, 13);
    tt_a2_g(t, 2, 6, 10, 14);
    tt_a2_g(t, 3, 7, 11, 15);
    tt_a2_g(t, 0, 5, 10, 15);
    tt_a2_g(t, 1, 6, 11, 12);
    tt_a2_g(t, 2, 7, 8, 13);
    tt_a2_g(t, 3, 4, 9, 14);
    for (int i = 0; i < 16; i++) v[at[i]] = t[i];
}

static void tt_a2_permute(uint64_t *v) {
    int at[16];
    for (int i = 0; i < 8; i++) {
        for (int k = 0; k < 16; k++) at[k] = 16 * i + k;
        tt_a2_round(v, at);
    }
    for (int i = 0; i < 8; i++) {
        for (int k = 0; k < 16; k++) at[k] = 2 * i + 16 * (k / 2) + k % 2;
        tt_a2_round(v, at);
    }
}

static void tt_a2_fill(const tt_a2_block *prev, const tt_a2_block *ref, tt_a2_block *next, bool mix) {
    tt_a2_block r, kept;
    for (int i = 0; i < 128; i++) r.v[i] = ref->v[i] ^ prev->v[i];
    kept = r;
    if (mix)
        for (int i = 0; i < 128; i++) kept.v[i] ^= next->v[i];
    tt_a2_permute(r.v);
    for (int i = 0; i < 128; i++) next->v[i] = kept.v[i] ^ r.v[i];
}

static void tt_a2_addresses(tt_a2_block *address, tt_a2_block *input, const tt_a2_block *zero) {
    input->v[6]++;
    tt_a2_fill(zero, input, address, false);
    tt_a2_fill(zero, address, address, false);
}

static uint64_t tt_a2_column(const tt_a2_job *j, uint64_t pass, uint64_t slice, uint64_t index, uint64_t pseudo,
                             bool same) {
    uint64_t base = pass == 0 ? slice * j->seg : j->q - j->seg;
    uint64_t area = same ? base + index - 1 : base - (index == 0 ? 1 : 0);
    uint64_t rel = pseudo * pseudo >> 32;
    rel = area - 1 - (area * rel >> 32);
    uint64_t start = (pass == 0 || slice == 3) ? 0 : (slice + 1) * j->seg;
    return (start + rel) % j->q;
}

static void tt_a2_segment(const tt_a2_job *j, uint64_t pass, uint64_t slice, uint64_t lane) {
    bool independent = j->kind == 1 || (j->kind == 2 && pass == 0 && slice < 2);
    bool first = pass == 0 && slice == 0;
    tt_a2_block zero, input, address;
    uint64_t start = first ? 2 : 0, at = lane * j->q + slice * j->seg + start;
    if (independent) {
        memset(&zero, 0, sizeof zero);
        memset(&input, 0, sizeof input);
        input.v[0] = pass;
        input.v[1] = lane;
        input.v[2] = slice;
        input.v[3] = j->blocks;
        input.v[4] = j->passes;
        input.v[5] = (uint64_t)j->kind;
        if (first) tt_a2_addresses(&address, &input, &zero);
    }
    for (uint64_t i = start; i < j->seg; i++, at++) {
        uint64_t prev = at % j->q == 0 ? at + j->q - 1 : at - 1, pseudo;
        if (independent) {
            if (i % 128 == 0) tt_a2_addresses(&address, &input, &zero);
            pseudo = address.v[i % 128];
        } else {
            pseudo = j->mem[prev].v[0];
        }
        uint64_t lane_of = first ? lane : (pseudo >> 32) % j->lanes;
        uint64_t column = tt_a2_column(j, pass, slice, i, pseudo & UINT64_C(0xffffffff), lane_of == lane);
        tt_a2_fill(&j->mem[prev], &j->mem[lane_of * j->q + column], &j->mem[at], j->version != 16 && pass > 0);
    }
}

static void tt_a2_initial(const tt_a2_job *j, const unsigned char *h0) {
    unsigned char in[72], raw[1024];
    memcpy(in, h0, 64);
    for (uint64_t lane = 0; lane < j->lanes; lane++) {
        for (uint64_t b = 0; b < 2; b++) {
            for (int i = 0; i < 4; i++) in[64 + i] = (unsigned char)(b >> (8 * i));
            for (int i = 0; i < 4; i++) in[68 + i] = (unsigned char)(lane >> (8 * i));
            tt_a2_hprime(raw, 1024, in, 72);
            for (int i = 0; i < 128; i++) j->mem[lane * j->q + b].v[i] = tt_b2_load(raw + 8 * i);
        }
    }
}

static bool tt_a2_valid(tt_bytes *salt, int64_t t, int64_t m, int64_t p, int64_t len, int64_t kind, int64_t version,
                        int line) {
    const char *why = NULL;
    if (salt->len < 8) why = "Salt is too short";
    else if (t < 1 || t > UINT32_MAX) why = "Time cost is invalid";
    else if (p < 1 || p > 0xffffff) why = "Parallelism is invalid";
    else if (m < 8 * p || m > UINT32_MAX) why = "Memory cost is invalid";
    else if (len < 4 || len > UINT32_MAX) why = "Hash length is invalid";
    else if (kind < 0 || kind > 2 || (version != 16 && version != 19)) why = "Type or version is invalid";
    if (why) tt_raise(TT_VALUE_ERROR, why, line);
    return why == NULL;
}

static void tt_a2_tag(const tt_a2_job *j, unsigned char *tag, size_t len) {
    uint64_t sum[128] = {0};
    unsigned char raw[1024];
    for (uint64_t lane = 0; lane < j->lanes; lane++)
        for (int i = 0; i < 128; i++) sum[i] ^= j->mem[lane * j->q + j->q - 1].v[i];
    for (int i = 0; i < 128; i++) tt_b2_store(raw + 8 * i, sum[i]);
    tt_a2_hprime(tag, len, raw, 1024);
    tt_a2_wipe(sum, sizeof sum);
    tt_a2_wipe(raw, sizeof raw);
}

static tt_bytes tt_argon2_hash(tt_bytes *pw, tt_bytes *salt, tt_bytes *secret, tt_bytes *data, int64_t t, int64_t m,
                               int64_t p, int64_t len, int64_t kind, int64_t version, int line) {
    if (!tt_a2_valid(salt, t, m, p, len, kind, version, line)) return tt_no_str();
    uint64_t lanes = (uint64_t)p, blocks = (uint64_t)m / (4 * lanes) * (4 * lanes);
    tt_a2_job job = {NULL, lanes, blocks / lanes, blocks / lanes / 4, blocks, (uint64_t)t, (int)kind, (int)version};
    job.mem = malloc((size_t)tt_size(0, (int64_t)blocks, (int64_t)sizeof(tt_a2_block)));
    if (!job.mem) {
        tt_raise(TT_MEMORY_ERROR, "Argon2 could not get the memory it needs", line);
        return tt_no_str();
    }
    unsigned char h0[64];
    tt_b2_state s;
    tt_b2_init(&s, 64);
    int64_t head[6] = {p, len, m, t, version, kind};
    for (int i = 0; i < 6; i++) tt_b2_u32(&s, (uint64_t)head[i]);
    tt_b2_part(&s, pw);
    tt_b2_part(&s, salt);
    tt_b2_part(&s, secret);
    tt_b2_part(&s, data);
    tt_b2_final(&s, h0);
    tt_a2_initial(&job, h0);
    for (uint64_t pass = 0; pass < job.passes; pass++)
        for (uint64_t slice = 0; slice < 4; slice++)
            for (uint64_t lane = 0; lane < job.lanes; lane++) tt_a2_segment(&job, pass, slice, lane);
    tt_bytes r = tt_str_alloc(len, len);
    tt_a2_tag(&job, (unsigned char *)r.ptr, (size_t)len);
    tt_a2_wipe(job.mem, (size_t)blocks * sizeof(tt_a2_block));
    free(job.mem);
    tt_a2_wipe(h0, sizeof h0);
    return r;
}
