typedef struct {
    uint32_t w[1042];
} tt_bf_state;

typedef struct {
    char minor;
    unsigned cost;
    unsigned char salt[16];
} tt_bc_setting;

static const char tt_bc_alphabet[] = "./ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
static const char tt_bc_magic[] = "OrpheanBeholderScryDoubt";

static void tt_bc_wipe(void *p, size_t n) {
    volatile unsigned char *q = p;
    while (n--) *q++ = 0;
}

static uint32_t tt_bf_mix(const tt_bf_state *c, uint32_t x) {
    const uint32_t *s = c->w + 18;
    return ((s[x >> 24] + s[256 + ((x >> 16) & 255u)]) ^ s[512 + ((x >> 8) & 255u)]) + s[768 + (x & 255u)];
}

static void tt_bf_encipher(const tt_bf_state *c, uint32_t *xl, uint32_t *xr) {
    const uint32_t *p = c->w;
    uint32_t l = *xl ^ p[0], r = *xr;
    for (int n = 1; n < 16; n += 2) {
        r ^= tt_bf_mix(c, l) ^ p[n];
        l ^= tt_bf_mix(c, r) ^ p[n + 1];
    }
    *xl = r ^ p[17];
    *xr = l;
}

static uint32_t tt_bf_word(const unsigned char *data, size_t bytes, size_t *at) {
    uint32_t w = 0;
    size_t j = *at;
    for (int i = 0; i < 4; i++, j++) {
        if (j >= bytes) j = 0;
        w = (w << 8) | data[j];
    }
    *at = j;
    return w;
}

static void tt_bf_expand(tt_bf_state *c, const unsigned char *data, size_t data_bytes, const unsigned char *key,
                         size_t key_bytes) {
    size_t keyed = 0, mixed = 0;
    uint32_t l = 0, r = 0;
    for (int i = 0; i < 18; i++) c->w[i] ^= tt_bf_word(key, key_bytes, &keyed);
    for (int i = 0; i < 1042; i += 2) {
        if (data) {
            l ^= tt_bf_word(data, data_bytes, &mixed);
            r ^= tt_bf_word(data, data_bytes, &mixed);
        }
        tt_bf_encipher(c, &l, &r);
        c->w[i] = l;
        c->w[i + 1] = r;
    }
}

static int tt_bc_digit(unsigned char c) {
    const char *at = memchr(tt_bc_alphabet, c, 64);
    return at ? (int)(at - tt_bc_alphabet) : -1;
}

static bool tt_bc_decode(unsigned char *out, size_t bytes, const unsigned char *in) {
    size_t at = 0, pos = 0;
    while (at < bytes) {
        int c[4] = {0, 0, 0, 0};
        size_t need = bytes - at < 3 ? bytes - at + 1 : 4;
        for (size_t i = 0; i < need; i++) {
            c[i] = tt_bc_digit(in[pos + i]);
            if (c[i] < 0) return false;
        }
        out[at++] = (unsigned char)((c[0] << 2) | ((c[1] & 0x30) >> 4));
        if (at < bytes) out[at++] = (unsigned char)(((c[1] & 0x0f) << 4) | ((c[2] & 0x3c) >> 2));
        if (at < bytes) out[at++] = (unsigned char)(((c[2] & 0x03) << 6) | c[3]);
        pos += 4;
    }
    return true;
}

static void tt_bc_encode(char *out, const unsigned char *data, size_t len) {
    size_t at = 0;
    for (size_t i = 0; i < len; i += 3) {
        uint32_t c1 = data[i], c2 = i + 1 < len ? data[i + 1] : 0, c3 = i + 2 < len ? data[i + 2] : 0;
        out[at++] = tt_bc_alphabet[c1 >> 2];
        out[at++] = tt_bc_alphabet[((c1 & 3) << 4) | (c2 >> 4)];
        if (i + 1 >= len) break;
        out[at++] = tt_bc_alphabet[((c2 & 15) << 2) | (c3 >> 6)];
        if (i + 2 >= len) break;
        out[at++] = tt_bc_alphabet[c3 & 63];
    }
}

static const unsigned char *tt_bc_raw(const tt_bytes *s) { return (const unsigned char *)s->ptr; }

static const unsigned char *tt_bc_cost(const unsigned char *p, const unsigned char *end, unsigned *cost) {
    const unsigned char *from = p + (p < end && *p == '+');
    *cost = 0;
    for (p = from; p < end && *p >= '0' && *p <= '9' && *cost < 100; p++) *cost = *cost * 10 + (unsigned)(*p - '0');
    return p > from && p < end && *p == '$' ? p + 1 : NULL;
}

static bool tt_bc_parse(tt_bytes *s, tt_bc_setting *out) {
    const unsigned char *p = tt_bc_raw(s);
    if (s->len < 4 || p[0] != '$' || p[1] != '2' || p[3] != '$') return false;
    if (p[2] == 0 || strchr("abxy", p[2]) == NULL) return false;
    out->minor = (char)p[2];
    const unsigned char *end = p + s->len, *salt = tt_bc_cost(p + 4, end, &out->cost);
    if (salt == NULL || end - salt < 22) return false;
    return out->cost >= 4 && out->cost <= 31 && tt_bc_decode(out->salt, 16, salt);
}

static void tt_bc_heading(char *out, char minor, unsigned cost) {
    out[0] = '$';
    out[1] = '2';
    out[2] = minor;
    out[3] = '$';
    out[4] = (char)('0' + cost / 10);
    out[5] = (char)('0' + cost % 10);
    out[6] = '$';
}

static tt_bytes tt_bcrypt_hash(tt_bytes *password, tt_bytes *setting, int line) {
    tt_bc_setting cfg;
    if (!tt_bc_parse(setting, &cfg)) {
        tt_raise(TT_VALUE_ERROR, "Invalid salt", line);
        return tt_no_str();
    }
    unsigned char key[73];
    size_t key_len = password->len > 72 ? 72 : (size_t)password->len;
    if (key_len) memcpy(key, password->ptr, key_len);
    key[key_len++] = 0;
    tt_bf_state st;
    memcpy(st.w, tt_bf_pi, sizeof st.w);
    tt_bf_expand(&st, cfg.salt, 16, key, key_len);
    uint64_t rounds = (uint64_t)1 << cfg.cost;
    for (uint64_t k = 0; k < rounds; k++) {
        tt_bf_expand(&st, NULL, 0, key, key_len);
        tt_bf_expand(&st, NULL, 0, cfg.salt, 16);
    }
    uint32_t words[6];
    size_t at = 0;
    for (int i = 0; i < 6; i++) words[i] = tt_bf_word((const unsigned char *)tt_bc_magic, 24, &at);
    for (int k = 0; k < 64; k++)
        for (int i = 0; i < 6; i += 2) tt_bf_encipher(&st, &words[i], &words[i + 1]);
    unsigned char cipher[24];
    for (int i = 0; i < 24; i++) cipher[i] = (unsigned char)(words[i / 4] >> (24 - 8 * (i % 4)));
    char out[60];
    tt_bc_heading(out, cfg.minor, cfg.cost);
    tt_bc_encode(out + 7, cfg.salt, 16);
    tt_bc_encode(out + 29, cipher, 23);
    tt_bc_wipe(&st, sizeof st);
    tt_bc_wipe(key, sizeof key);
    return tt_bytes_new(out, 60);
}

static tt_bytes tt_bcrypt_salt(tt_bytes *raw, int64_t rounds, tt_bytes *prefix, int line) {
    if (prefix->len != 2 || prefix->ptr[0] != '2' || (prefix->ptr[1] != 'a' && prefix->ptr[1] != 'b')) {
        tt_raise(TT_VALUE_ERROR, "Supported prefixes are b'2a' or b'2b'", line);
        return tt_no_str();
    }
    if (rounds < 4 || rounds > 31 || raw->len != 16) {
        tt_raise(TT_VALUE_ERROR, "Invalid rounds", line);
        return tt_no_str();
    }
    char out[29];
    tt_bc_heading(out, prefix->ptr[1], (unsigned)rounds);
    tt_bc_encode(out + 7, (const unsigned char *)raw->ptr, 16);
    return tt_bytes_new(out, 29);
}
