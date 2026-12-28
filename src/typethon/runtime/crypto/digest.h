#include <fcntl.h>
#include <time.h>

typedef union {
    uint32_t w[8];
    uint64_t q[8];
} tt_md_state;

typedef struct {
    const char *name, *names;
    int size, block, word, count;
    bool big;
    void (*step)(tt_md_state *s, const unsigned char *p);
    const void *iv;
} tt_md_algo;

static const uint32_t tt_md5_iv[4] = {0x67452301u, 0xefcdab89u, 0x98badcfeu, 0x10325476u};
static const uint32_t tt_sha1_iv[5] = {0x67452301u, 0xefcdab89u, 0x98badcfeu, 0x10325476u, 0xc3d2e1f0u};
static const int tt_md5_s[64] = {7, 12, 17, 22, 7, 12, 17, 22, 7, 12, 17, 22, 7, 12, 17, 22, 5, 9, 14, 20, 5, 9,
                                 14, 20, 5, 9, 14, 20, 5, 9, 14, 20, 4, 11, 16, 23, 4, 11, 16, 23, 4, 11, 16, 23,
                                 4, 11, 16, 23, 6, 10, 15, 21, 6, 10, 15, 21, 6, 10, 15, 21, 6, 10, 15, 21};

static uint32_t tt_rotl32(uint32_t x, int n) { return (x << n) | (x >> (32 - n)); }
static uint32_t tt_rotr32(uint32_t x, int n) { return (x >> n) | (x << (32 - n)); }
static uint64_t tt_rotr64(uint64_t x, int n) { return (x >> n) | (x << (64 - n)); }

static uint32_t tt_md_load(const unsigned char *p, bool big) {
    uint32_t x = 0;
    for (int i = 0; i < 4; i++) x |= (uint32_t)p[big ? 3 - i : i] << (8 * i);
    return x;
}

static void tt_md_block(uint32_t *w, const unsigned char *p, bool big) {
    for (int i = 0; i < 16; i++) w[i] = tt_md_load(p + 4 * i, big);
}

static void tt_md_store(unsigned char *p, uint64_t x, int bytes, bool big) {
    for (int i = 0; i < bytes; i++) p[big ? bytes - 1 - i : i] = (unsigned char)(x >> (8 * i));
}

static unsigned char *tt_md_pad(const unsigned char *p, size_t n, size_t block, bool big, size_t *total) {
    size_t used = (size_t)tt_size((int64_t)n, 1, (int64_t)(block / 8 + 1));
    size_t rest = (used + block - 1) / block * block;
    unsigned char *m = tt_alloc(rest);
    if (n) memcpy(m, p, n);
    memset(m + n, 0, rest - n);
    m[n] = 0x80;
    tt_md_store(m + rest - 8, (uint64_t)n * 8, 8, big);
    *total = rest;
    return m;
}

static void tt_md5_step(tt_md_state *s, const unsigned char *p) {
    uint32_t m[16], a = s->w[0], b = s->w[1], c = s->w[2], d = s->w[3];
    tt_md_block(m, p, false);
    for (int i = 0; i < 64; i++) {
        uint32_t f = i < 16 ? (b & c) | (~b & d) : i < 32 ? (d & b) | (~d & c) : i < 48 ? b ^ c ^ d : c ^ (b | ~d);
        int g = i < 16 ? i : i < 32 ? (5 * i + 1) % 16 : i < 48 ? (3 * i + 5) % 16 : 7 * i % 16;
        f += a + tt_md5_t[i] + m[g];
        a = d;
        d = c;
        c = b;
        b += tt_rotl32(f, tt_md5_s[i]);
    }
    s->w[0] += a;
    s->w[1] += b;
    s->w[2] += c;
    s->w[3] += d;
}

static void tt_sha1_step(tt_md_state *s, const unsigned char *p) {
    uint32_t w[80], v[5];
    tt_md_block(w, p, true);
    for (int i = 16; i < 80; i++) w[i] = tt_rotl32(w[i - 3] ^ w[i - 8] ^ w[i - 14] ^ w[i - 16], 1);
    memcpy(v, s->w, sizeof v);
    for (int i = 0; i < 80; i++) {
        uint32_t b = v[1], c = v[2], d = v[3];
        uint32_t f = i < 20 ? (b & c) | (~b & d) : (i < 40 || i >= 60) ? b ^ c ^ d : (b & c) | (b & d) | (c & d);
        uint32_t k = i < 20 ? 0x5a827999u : i < 40 ? 0x6ed9eba1u : i < 60 ? 0x8f1bbcdcu : 0xca62c1d6u;
        uint32_t t = tt_rotl32(v[0], 5) + f + v[4] + k + w[i];
        memmove(v + 1, v, 4 * sizeof v[0]);
        v[2] = tt_rotl32(v[2], 30);
        v[0] = t;
    }
    for (int i = 0; i < 5; i++) s->w[i] += v[i];
}

static void tt_sha256_step(tt_md_state *s, const unsigned char *p) {
    uint32_t w[64], v[8];
    tt_md_block(w, p, true);
    for (int i = 16; i < 64; i++) {
        uint32_t a = w[i - 15], b = w[i - 2];
        uint32_t s0 = tt_rotr32(a, 7) ^ tt_rotr32(a, 18) ^ (a >> 3);
        uint32_t s1 = tt_rotr32(b, 17) ^ tt_rotr32(b, 19) ^ (b >> 10);
        w[i] = w[i - 16] + s0 + w[i - 7] + s1;
    }
    memcpy(v, s->w, sizeof v);
    for (int i = 0; i < 64; i++) {
        uint32_t a = v[0], e = v[4];
        uint32_t big1 = tt_rotr32(e, 6) ^ tt_rotr32(e, 11) ^ tt_rotr32(e, 25), choose = (e & v[5]) ^ (~e & v[6]);
        uint32_t big0 = tt_rotr32(a, 2) ^ tt_rotr32(a, 13) ^ tt_rotr32(a, 22);
        uint32_t major = (a & v[1]) ^ (a & v[2]) ^ (v[1] & v[2]);
        uint32_t t1 = v[7] + big1 + choose + tt_sha256_k[i] + w[i];
        memmove(v + 1, v, 7 * sizeof v[0]);
        v[4] += t1;
        v[0] = t1 + big0 + major;
    }
    for (int i = 0; i < 8; i++) s->w[i] += v[i];
}

static void tt_sha512_step(tt_md_state *s, const unsigned char *p) {
    uint64_t w[80], v[8];
    for (int i = 0; i < 16; i++) w[i] = ((uint64_t)tt_md_load(p + 8 * i, true) << 32) | tt_md_load(p + 8 * i + 4, true);
    for (int i = 16; i < 80; i++) {
        uint64_t a = w[i - 15], b = w[i - 2];
        uint64_t s0 = tt_rotr64(a, 1) ^ tt_rotr64(a, 8) ^ (a >> 7);
        uint64_t s1 = tt_rotr64(b, 19) ^ tt_rotr64(b, 61) ^ (b >> 6);
        w[i] = w[i - 16] + s0 + w[i - 7] + s1;
    }
    memcpy(v, s->q, sizeof v);
    for (int i = 0; i < 80; i++) {
        uint64_t a = v[0], e = v[4];
        uint64_t big1 = tt_rotr64(e, 14) ^ tt_rotr64(e, 18) ^ tt_rotr64(e, 41), choose = (e & v[5]) ^ (~e & v[6]);
        uint64_t big0 = tt_rotr64(a, 28) ^ tt_rotr64(a, 34) ^ tt_rotr64(a, 39);
        uint64_t major = (a & v[1]) ^ (a & v[2]) ^ (v[1] & v[2]);
        uint64_t t1 = v[7] + big1 + choose + tt_sha512_k[i] + w[i];
        memmove(v + 1, v, 7 * sizeof v[0]);
        v[4] += t1;
        v[0] = t1 + big0 + major;
    }
    for (int i = 0; i < 8; i++) s->q[i] += v[i];
}

static const tt_md_algo tt_md_algos[] = {
    {"md5", "md5", 16, 64, 4, 4, false, tt_md5_step, tt_md5_iv},
    {"sha1", "sha1:sha-1", 20, 64, 4, 5, true, tt_sha1_step, tt_sha1_iv},
    {"sha224", "sha224:sha-224:sha2-224", 28, 64, 4, 8, true, tt_sha256_step, tt_sha224_iv},
    {"sha256", "sha256:sha-256:sha2-256", 32, 64, 4, 8, true, tt_sha256_step, tt_sha256_iv},
    {"sha384", "sha384:sha-384:sha2-384", 48, 128, 8, 8, true, tt_sha512_step, tt_sha384_iv},
    {"sha512", "sha512:sha-512:sha2-512", 64, 128, 8, 8, true, tt_sha512_step, tt_sha512_iv},
};

static const char *const tt_md_missing[] = {"sha3_224:sha3-224", "sha3_256:sha3-256", "sha3_384:sha3-384",
                                            "sha3_512:sha3-512", "shake_128:shake-128:shake128",
                                            "shake_256:shake-256:shake256", "blake2b:blake2b512:blake2b-512",
                                            "blake2s:blake2s256:blake2s-256", "ripemd160:ripemd-160:ripemd:rmd160",
                                            "sm3", "md5-sha1", "sha512_224:sha512-224:sha-512/224:sha2-512/224",
                                            "sha512_256:sha512-256:sha-512/256:sha2-512/256"};

static void tt_md_run(const tt_md_algo *a, const unsigned char *p, size_t n, unsigned char *out) {
    tt_md_state s = {{0}};
    size_t total = 0, block = (size_t)a->block;
    memcpy(&s, a->iv, (size_t)(a->count * a->word));
    unsigned char *m = tt_md_pad(p, n, block, a->big, &total);
    for (size_t at = 0; at < total; at += block) a->step(&s, m + at);
    for (int i = 0; i < a->size / a->word; i++)
        tt_md_store(out + i * a->word, a->word == 8 ? s.q[i] : s.w[i], a->word, a->big);
    tt_free(m);
}

static bool tt_md_named(const char *names, tt_str *name) {
    for (const char *at = names; *at != 0;) {
        size_t n = strcspn(at, ":"), same = 0;
        while (same < n && n == (size_t)name->len && tt_tolower((unsigned char)name->ptr[same]) == at[same]) same++;
        if (same == n) return true;
        at += n + (at[n] != 0);
    }
    return false;
}

static void tt_md_unknown(tt_str *name, const char *lead, bool shown, int line) {
    tt_str none = tt_no_str();
    for (size_t i = 0; i < sizeof tt_md_missing / sizeof tt_md_missing[0]; i++) {
        if (!tt_md_named(tt_md_missing[i], name)) continue;
        tt_raise_named(TT_NOT_IMPLEMENTED_ERROR, "typethon provides no hash algorithm ", name, line);
        return;
    }
    tt_raise_named(TT_VALUE_ERROR, lead, shown ? name : &none, line);
}

static const tt_md_algo *tt_md_known(tt_str *name) {
    for (size_t i = 0; i < sizeof tt_md_algos / sizeof tt_md_algos[0]; i++)
        if (tt_md_named(tt_md_algos[i].names, name)) return &tt_md_algos[i];
    return NULL;
}

static const tt_md_algo *tt_md_find(tt_str *name, int line) {
    const tt_md_algo *found = tt_md_known(name);
    if (!found) tt_md_unknown(name, "unsupported hash type ", true, line);
    return found;
}

static tt_bytes tt_md_result(const tt_md_algo *a, const unsigned char *out) {
    return tt_bytes_new((const char *)out, a->size);
}

static tt_bytes tt_digest_hash(tt_str *name, tt_bytes *data, int line) {
    const tt_md_algo *a = tt_md_find(name, line);
    unsigned char out[64];
    if (!a) return tt_no_str();
    tt_md_run(a, (const unsigned char *)data->ptr, (size_t)data->len, out);
    return tt_md_result(a, out);
}

static tt_str tt_digest_name(tt_str *name, int line) {
    const tt_md_algo *n = tt_md_find(name, line);
    return n ? tt_fixed_str(n->name) : tt_no_str();
}

static int64_t tt_digest_size(tt_str *name, int line) { const tt_md_algo *s = tt_md_find(name, line); return s ? s->size : 0; }

static int64_t tt_digest_block(tt_str *name, int line) { const tt_md_algo *b = tt_md_find(name, line); return b ? b->block : 0; }

static void tt_md_hmac(const tt_md_algo *a, tt_str *key, const unsigned char *msg, size_t mlen, unsigned char *out) {
    size_t block = (size_t)a->block, size = (size_t)a->size;
    unsigned char kb[128] = {0}, pad[192], mid[64];
    if ((size_t)key->len > block) tt_md_run(a, (const unsigned char *)key->ptr, (size_t)key->len, kb);
    else if (key->len) memcpy(kb, key->ptr, (size_t)key->len);
    size_t total = (size_t)tt_size((int64_t)block, 1, (int64_t)mlen);
    unsigned char *buf = tt_alloc(total);
    for (size_t i = 0; i < block; i++) buf[i] = kb[i] ^ 0x36;
    if (mlen) memcpy(buf + block, msg, mlen);
    tt_md_run(a, buf, total, mid);
    tt_free(buf);
    for (size_t i = 0; i < block; i++) pad[i] = kb[i] ^ 0x5c;
    memcpy(pad + block, mid, size);
    tt_md_run(a, pad, block + size, out);
}

static tt_bytes tt_digest_hmac(tt_str *name, tt_bytes *key, tt_bytes *msg, int line) {
    const tt_md_algo *mac = tt_md_find(name, line);
    unsigned char out[64];
    if (!mac) return tt_no_str();
    tt_md_hmac(mac, key, (const unsigned char *)msg->ptr, (size_t)msg->len, out);
    return tt_md_result(mac, out);
}

static tt_bytes tt_digest_pbkdf2(tt_str *name, tt_bytes *pw, tt_bytes *salt, int64_t rounds, int64_t want, bool given,
                                 int line) {
    const tt_md_algo *kdf = tt_md_known(name);
    if (!kdf) {
        tt_md_unknown(name, TT_KDF_REFUSES, TT_KDF_SHOWS_NAME, line);
        return tt_no_str();
    }
    if (rounds < 1 || (given && want < 1)) {
        tt_raise(TT_VALUE_ERROR, rounds < 1 ? "iteration value must be greater than 0." : "key length must be greater than 0.", line);
        return tt_no_str();
    }
    size_t size = (size_t)kdf->size, seed_len = (size_t)tt_size(salt->len, 1, 4);
    int64_t len = given ? want : kdf->size;
    tt_bytes r = tt_str_try(len, len, line);
    if (!r.len) return r;
    unsigned char *seed = tt_alloc(seed_len), u[64], t[64];
    if (salt->len) memcpy(seed, salt->ptr, (size_t)salt->len);
    for (int64_t index = 1, at = 0; at < len; index++, at += (int64_t)size) {
        tt_md_store(seed + salt->len, (uint64_t)index, 4, true);
        tt_md_hmac(kdf, pw, seed, seed_len, u);
        memcpy(t, u, size);
        for (int64_t k = 1; k < rounds; k++) {
            tt_md_hmac(kdf, pw, u, size, u);
            for (size_t j = 0; j < size; j++) t[j] ^= u[j];
        }
        size_t take = len - at < (int64_t)size ? (size_t)(len - at) : size;
        memcpy(r.ptr + at, t, take);
    }
    tt_free(seed);
    return r;
}

static bool tt_digest_equal_bytes(tt_bytes *a, tt_bytes *b, int line) {
    unsigned char diff = a->len != b->len;
    (void)line;
    for (int64_t i = 0; i < b->len; i++) diff |= (unsigned char)((i < a->len ? a->ptr[i] : 0) ^ b->ptr[i]);
    return diff == 0;
}

static bool tt_digest_equal_text(tt_str *a, tt_str *b, int line) {
    if (a->chars != a->len || b->chars != b->len) {
        tt_raise(TT_TYPE_ERROR, "comparing strings with non-ASCII characters is not supported", line);
        return false;
    }
    return tt_digest_equal_bytes(a, b, line);
}

static void tt_md_random(unsigned char *p, size_t n, int line) {
    if (!tt_entropy(p, n)) tt_raise(TT_O_S_ERROR, "the system random source failed", line);
}

static int64_t tt_digest_now(int line) {
    (void)line;
    return (int64_t)time(NULL);
}

static int64_t tt_digest_random_below(int64_t bound, int line) {
    uint64_t x = 0, span = (uint64_t)(bound > 0 ? bound : 1), limit = (UINT64_MAX / span) * span;
    if (bound <= 0) {
        tt_raise(TT_VALUE_ERROR, "Upper bound must be positive.", line);
        return 0;
    }
    do tt_md_random((unsigned char *)&x, sizeof x, line);
    while (x >= limit && !tt_unwinding);
    return (int64_t)(x % span);
}

static const char tt_b64_digits[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";

static bool tt_b64_altchars(tt_bytes *alt, int line) {
    if (alt->len == 2) return true;
    tt_text text = {0};
    tt_text *was = tt_capture(&text);
    tt_repr_bytes(alt);
    tt_capture(was);
    tt_raise_text(TT_ASSERTION_ERROR, &text, text.len, line);
    return false;
}

static tt_bytes tt_digest_b64_encode(tt_bytes *s, tt_bytes *alt, int line) {
    if (!tt_b64_altchars(alt, line)) return tt_no_str();
    char table[64];
    memcpy(table, tt_b64_digits, 62);
    table[62] = alt->ptr[0];
    table[63] = alt->ptr[1];
    const unsigned char *p = (const unsigned char *)s->ptr;
    int64_t n = tt_size(0, (s->len + 2) / 3, 4), at = 0;
    tt_bytes r = tt_str_alloc(n, n);
    for (int64_t i = 0; i < s->len; i += 3) {
        int64_t left = s->len - i;
        uint32_t chunk = (uint32_t)p[i] << 16;
        if (left > 1) chunk |= (uint32_t)p[i + 1] << 8;
        if (left > 2) chunk |= p[i + 2];
        r.ptr[at++] = table[chunk >> 18];
        r.ptr[at++] = table[(chunk >> 12) & 63];
        r.ptr[at++] = left > 1 ? table[(chunk >> 6) & 63] : '=';
        r.ptr[at++] = left > 2 ? table[chunk & 63] : '=';
    }
    return r;
}

static bool tt_md_ascii(tt_str *s, bool text, int line) {
    if (!text || s->chars == s->len) return true;
    tt_raise(TT_VALUE_ERROR, "string argument should contain only ASCII characters", line);
    return false;
}

static void tt_b64_values(unsigned char *value, tt_bytes *alt) {
    memset(value, 0xff, 256);
    for (int i = 0; i < 64; i++) value[(unsigned char)(i < 62 ? tt_b64_digits[i] : i == 62 ? '+' : '/')] = (unsigned char)i;
    value[(unsigned char)alt->ptr[0]] = 62;
    value[(unsigned char)alt->ptr[1]] = 63;
}

static tt_bytes tt_b64_uneven(int64_t count, int line) {
    char said[160];
    snprintf(said, sizeof said, "Invalid base64-encoded string: number of data characters (%lld) cannot be 1 more than a multiple of 4",
             (long long)count);
    tt_raise(TT_BASE64_ERROR, said, line);
    return tt_no_str();
}

static const char *tt_b64_wrong_padding(int64_t count, int64_t pads, bool followed) {
    int64_t quad = count % 4;
    if (count == 0) return "Leading padding not allowed";
    if (quad == 0 && TT_B64_EXCESS) return "Excess padding not allowed";
    if (quad < 2) return NULL;
    if (TT_B64_READS_ON) return quad + pads > 4 ? "Excess padding not allowed" : NULL;
    return quad + pads > 4 || (quad + pads == 4 && followed) ? "Excess data after padding" : NULL;
}

static const char *tt_b64_wrong_tail(int64_t count, int64_t pads, bool digit) {
    if (!digit) return "Only base64 data is allowed";
    return TT_B64_READS_ON && count % 4 + pads == 4 ? "Excess data after padding" : "Discontinuous padding not allowed";
}

typedef struct {
    int64_t count;
    int64_t pads;
    int64_t end;
    bool uneven;
    const char *wrong;
} tt_b64_shape;

static bool tt_b64_digit(const tt_str *s, int64_t i, const unsigned char *value) {
    return value[(unsigned char)s->ptr[i]] < 64;
}

static tt_b64_shape tt_b64_strict(const tt_str *s, const unsigned char *value) {
    tt_b64_shape r = {0};
    while (r.end < s->len && tt_b64_digit(s, r.end, value)) r.end++;
    r.count = r.end;
    while (r.end + r.pads < s->len && s->ptr[r.end + r.pads] == '=') r.pads++;
    bool followed = r.end + r.pads < s->len;
    if (r.pads > 0) r.wrong = tt_b64_wrong_padding(r.count, r.pads, followed);
    r.uneven = r.pads > 0 && r.count % 4 == 1 && TT_B64_READS_ON;
    if (r.wrong == NULL && !r.uneven && followed) r.wrong = tt_b64_wrong_tail(r.count, r.pads, tt_b64_digit(s, r.end + r.pads, value));
    return r;
}

static tt_b64_shape tt_b64_loose(const tt_str *s, const unsigned char *value) {
    tt_b64_shape r = {0};
    for (; r.end < s->len; r.end++) {
        bool digit = tt_b64_digit(s, r.end, value), pad = s->ptr[r.end] == '=';
        r.count += digit;
        r.pads = digit ? 0 : r.pads + pad;
        if (pad && !TT_B64_READS_ON && r.count % 4 > 1 && r.count % 4 + r.pads >= 4) break;
    }
    return r;
}

static tt_bytes tt_md_b64_decode(tt_str *s, tt_bytes *alt, bool strict, bool text, int line) {
    if (!tt_md_ascii(s, text, line) || !tt_b64_altchars(alt, line)) return tt_no_str();
    unsigned char value[256];
    tt_b64_values(value, alt);
    tt_b64_shape shape = strict ? tt_b64_strict(s, value) : tt_b64_loose(s, value);
    int64_t quad = shape.count % 4, out = 0;
    if (shape.uneven || (shape.wrong == NULL && quad == 1)) return tt_b64_uneven(shape.count, line);
    if (shape.wrong == NULL && quad > 1 && quad + shape.pads < 4) shape.wrong = "Incorrect padding";
    if (shape.wrong != NULL) {
        tt_raise(TT_BASE64_ERROR, shape.wrong, line);
        return tt_no_str();
    }
    int64_t n = shape.count / 4 * 3 + (quad > 1 ? quad - 1 : 0);
    tt_bytes r = tt_str_alloc(n, n);
    uint32_t held = 0;
    int bits = 0;
    for (int64_t i = 0; i < shape.end && out < n; i++) {
        unsigned char v = value[(unsigned char)s->ptr[i]];
        if (v >= 64) continue;
        held = (held << 6 | v) & 0xffffff;
        bits += 6;
        if (bits < 8) continue;
        bits -= 8;
        r.ptr[out++] = (char)(held >> bits);
    }
    return r;
}

static tt_bytes tt_digest_b64_decode_text(tt_str *s, tt_bytes *alt, bool strict, int line) {
    return tt_md_b64_decode(s, alt, strict, true, line);
}

static tt_bytes tt_digest_b64_decode_bytes(tt_bytes *s, tt_bytes *alt, bool strict, int line) {
    return tt_md_b64_decode(s, alt, strict, false, line);
}

static int tt_md_nibble(unsigned char c, bool casefold) {
    bool lower = c >= 'a' && c <= 'f';
    return lower && !casefold ? -1 : tt_hex_digit(c);
}

static tt_bytes tt_md_unhex(tt_str *s, bool casefold, bool text, int line) {
    if (!tt_md_ascii(s, text, line)) return tt_no_str();
    for (int64_t i = 0; i < s->len; i++) {
        if (tt_md_nibble((unsigned char)s->ptr[i], casefold) >= 0) continue;
        tt_raise(TT_BASE64_ERROR, "Non-base16 digit found", line);
        return tt_no_str();
    }
    if (s->len % 2) {
        tt_raise(TT_BASE64_ERROR, "Odd-length string", line);
        return tt_no_str();
    }
    tt_bytes r = tt_str_alloc(s->len / 2, s->len / 2);
    for (int64_t i = 0; i < s->len / 2; i++) {
        int high = tt_md_nibble((unsigned char)s->ptr[2 * i], casefold);
        int low = tt_md_nibble((unsigned char)s->ptr[2 * i + 1], casefold);
        r.ptr[i] = (char)((high << 4) | low);
    }
    return r;
}

static tt_bytes tt_digest_unhex_text(tt_str *s, bool casefold, int line) { return tt_md_unhex(s, casefold, true, line); }

static tt_bytes tt_digest_unhex_bytes(tt_bytes *s, bool casefold, int line) { return tt_md_unhex(s, casefold, false, line); }
