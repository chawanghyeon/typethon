static void tt_b2s_g(uint32_t *v, int a, int b, int c, int d, uint32_t x, uint32_t y) {
    v[a] += v[b] + x;
    v[d] = tt_rotr32(v[d] ^ v[a], 16);
    v[c] += v[d];
    v[b] = tt_rotr32(v[b] ^ v[c], 12);
    v[a] += v[b] + y;
    v[d] = tt_rotr32(v[d] ^ v[a], 8);
    v[c] += v[d];
    v[b] = tt_rotr32(v[b] ^ v[c], 7);
}

static void tt_b2s_compress(uint32_t *h, const unsigned char *block, uint64_t count, bool last) {
    uint32_t m[16], v[16];
    tt_md_block(m, block, false);
    memcpy(v, h, 8 * sizeof v[0]);
    memcpy(v + 8, tt_sha256_iv, 8 * sizeof v[0]);
    v[12] ^= (uint32_t)count;
    v[13] ^= (uint32_t)(count >> 32);
    if (last) v[14] = ~v[14];
    for (int r = 0; r < 10; r++) {
        const unsigned char *k = tt_b2_sigma[r];
        for (int i = 0; i < 4; i++) tt_b2s_g(v, i, i + 4, i + 8, i + 12, m[k[2 * i]], m[k[2 * i + 1]]);
        for (int i = 0; i < 4; i++)
            tt_b2s_g(v, i, (i + 1) % 4 + 4, (i + 2) % 4 + 8, (i + 3) % 4 + 12, m[k[2 * i + 8]], m[k[2 * i + 9]]);
    }
    for (int i = 0; i < 8; i++) h[i] ^= v[i] ^ v[i + 8];
}

static void tt_b2s_run(uint32_t *h, const unsigned char *key, const tt_bytes *data) {
    int64_t skip = key ? 64 : 0, total = skip + data->len, done = 0;
    do {
        unsigned char block[64] = {0};
        int64_t left = total - done, n = left < 64 ? left : 64;
        if (done < skip) memcpy(block, key, 64);
        else if (n > 0) memcpy(block, data->ptr + (done - skip), (size_t)n);
        done += n;
        tt_b2s_compress(h, block, (uint64_t)done, done >= total);
    } while (done < total);
}

static void tt_b2_wide(const unsigned char *param, const unsigned char *key, tt_bytes *data, unsigned char *out) {
    tt_b2_state s;
    tt_b2_init(&s, param[0]);
    s.h[0] ^= (uint64_t)param[1] << 8;
    for (int i = 4; i < 8; i++) s.h[i] ^= tt_b2_load(param + 8 * i);
    if (key) tt_b2_update(&s, key, 128);
    if (data->len) tt_b2_update(&s, (const unsigned char *)data->ptr, (size_t)data->len);
    tt_b2_final(&s, out);
}

static void tt_b2_small(const unsigned char *param, const unsigned char *key, tt_bytes *data, unsigned char *out) {
    uint32_t h[8];
    for (int i = 0; i < 8; i++) h[i] = tt_sha256_iv[i] ^ tt_md_load(param + 4 * i, false);
    tt_b2s_run(h, key, data);
    for (int i = 0; i < 8; i++) tt_md_store(out + 4 * i, h[i], 4, false);
}

static tt_bytes tt_blake2_hash(tt_str *name, int64_t size, tt_bytes *key, tt_bytes *salt, tt_bytes *person,
                               tt_bytes *data, int line) {
    bool wide = name->ptr[name->len - 1] == 'b';
    int64_t word = wide ? 8 : 4;
    unsigned char padded[128] = {0}, param[64] = {0}, out[64];
    param[0] = (unsigned char)size;
    param[1] = (unsigned char)key->len;
    param[2] = 1;
    param[3] = 1;
    if (key->len) memcpy(padded, key->ptr, (size_t)key->len);
    if (salt->len) memcpy(param + 4 * word, salt->ptr, (size_t)salt->len);
    if (person->len) memcpy(param + 6 * word, person->ptr, (size_t)person->len);
    (wide ? tt_b2_wide : tt_b2_small)(param, key->len ? padded : NULL, data, out);
    return tt_bytes_new((const char *)out, size);
}
