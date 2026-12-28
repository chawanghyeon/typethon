typedef struct {
    uint8_t b[16];
} tt_UUID;

static const char tt_uuid_digits[] = "0123456789abcdef";

static tt_str tt_uuid_hex(tt_UUID u) {
    char out[32];
    for (int i = 0; i < 16; i++) {
        out[2 * i] = tt_uuid_digits[u.b[i] >> 4];
        out[2 * i + 1] = tt_uuid_digits[u.b[i] & 15];
    }
    return tt_str_new(out, 32);
}

static tt_str tt_uuid_str(tt_UUID u) {
    char out[36];
    int at = 0;
    for (int i = 0; i < 16; i++) {
        if (i == 4 || i == 6 || i == 8 || i == 10) out[at++] = '-';
        out[at++] = tt_uuid_digits[u.b[i] >> 4];
        out[at++] = tt_uuid_digits[u.b[i] & 15];
    }
    return tt_str_new(out, 36);
}

static void tt_print_UUID(tt_UUID u) {
    tt_str s = tt_uuid_str(u);
    tt_print_str(&s);
    tt_drop_str(&s);
}

static void tt_repr_UUID(tt_UUID *u) {
    tt_out_text("UUID('");
    tt_print_UUID(*u);
    tt_out_text("')");
}

static tt_str tt_uuid_repr(tt_UUID u) {
    tt_text t = {0};
    tt_text *was = tt_capture(&t);
    tt_repr_UUID(&u);
    tt_capture(was);
    return tt_text_str(&t);
}

static void tt_key_error_UUID(tt_UUID k, int line) {
    if (tt_unwinding) return;
    tt_text t = {0};
    tt_text *was = tt_capture(&t);
    tt_repr_UUID(&k);
    tt_raise_shown_key(&t, was, line);
    TT_GIVE_KEY(tt_key_error_UUID, &k);
}

static bool tt_eq_UUID(tt_UUID *a, tt_UUID *b) { return memcmp(a->b, b->b, 16) == 0; }

static bool tt_cmp_UUID(tt_UUID *a, tt_UUID *b, tt_op op) { return tt_order(memcmp(a->b, b->b, 16), op); }

static bool tt_lt_UUID(tt_UUID *a, tt_UUID *b) { return memcmp(a->b, b->b, 16) < 0; }

static int64_t tt_pyhash_UUID(tt_UUID *u) {
    uint64_t h = 0;
    for (int i = 0; i < 16; i++) h = (uint64_t)(((__uint128_t)h * 256 + u->b[i]) % 2305843009213693951ULL);
    return (int64_t)h;
}

static uint64_t tt_hash_UUID(tt_UUID *u) { return tt_mix((uint64_t)tt_pyhash_UUID(u)); }

static bool tt_uuid_trim(const char **p, const char **e, const char *chars) {
    bool cut = false;
    while (*p < *e && **p && strchr(chars, **p)) (*p)++, cut = true;
    while (*e > *p && (*e)[-1] && strchr(chars, (*e)[-1])) (*e)--, cut = true;
    return cut;
}

static int64_t tt_uuid_without(char *text, int64_t n, const char *word) {
    int64_t size = (int64_t)strlen(word), k = 0;
    for (int64_t i = 0; i < n;) {
        if (n - i >= size && memcmp(text + i, word, (size_t)size) == 0) i += size;
        else text[k++] = text[i++];
    }
    return k;
}

static int64_t tt_uuid_clean(const tt_str *s, char *out) {
    if (s->len) memcpy(out, s->ptr, (size_t)s->len);
    int64_t n = tt_uuid_without(out, tt_uuid_without(out, s->len, "urn:"), "uuid:");
    const char *p = out, *e = out + n;
    tt_uuid_trim(&p, &e, "{}");
    n = e - p;
    memmove(out, p, (size_t)n);
    return tt_uuid_without(out, n, "-");
}

static void tt_hex_number(tt_str *s, uint8_t out[16], int line);

static tt_UUID tt_uuid_from_str(tt_str *s, int line) {
    tt_UUID u = {{0}};
    char *clean = tt_alloc((size_t)tt_size(0, s->len, 1));
    int64_t n = tt_uuid_clean(s, clean);
    tt_str text = {clean, n, tt_count_chars(clean, n)};
    bool digits = n == 32;
    for (int64_t i = 0; i < n && digits; i++) digits = tt_hex_digit((unsigned char)clean[i]) >= 0;
    if (text.chars != 32) tt_raise(TT_VALUE_ERROR, "badly formed hexadecimal UUID string", line);
    else if (!digits) tt_hex_number(&text, u.b, line);
    for (int i = 0; i < 16 && digits; i++) u.b[i] = (uint8_t)(tt_hex_digit((unsigned char)clean[2 * i]) << 4 | tt_hex_digit((unsigned char)clean[2 * i + 1]));
    tt_free(clean);
    return u;
}

static void tt_uuid_stamp(tt_UUID *u, int version) {
    u->b[6] = (uint8_t)((u->b[6] & 0x0f) | version);
    u->b[8] = (uint8_t)((u->b[8] & 0x3f) | 0x80);
}

static tt_UUID tt_uuid4(int line) {
    tt_UUID u = {{0}};
    if (!tt_entropy(u.b, sizeof u.b)) tt_raise(TT_RUNTIME_ERROR, "no source of random bytes", line);
    tt_uuid_stamp(&u, 0x40);
    return u;
}

static uint32_t tt_sha1_rotl(uint32_t x, int k) { return (x << k) | (x >> (32 - k)); }

static void tt_sha1_block(uint32_t h[5], const uint8_t *chunk) {
    uint32_t w[80];
    for (int i = 0; i < 16; i++)
        w[i] = (uint32_t)chunk[4 * i] << 24 | (uint32_t)chunk[4 * i + 1] << 16 | (uint32_t)chunk[4 * i + 2] << 8 | chunk[4 * i + 3];
    for (int i = 16; i < 80; i++) w[i] = tt_sha1_rotl(w[i - 3] ^ w[i - 8] ^ w[i - 14] ^ w[i - 16], 1);
    uint32_t a = h[0], b = h[1], c = h[2], d = h[3], e = h[4];
    for (int i = 0; i < 80; i++) {
        uint32_t f = i < 20 ? (b & c) | (~b & d) : i < 40 || i >= 60 ? b ^ c ^ d : (b & c) | (b & d) | (c & d);
        uint32_t k = i < 20 ? 0x5A827999u : i < 40 ? 0x6ED9EBA1u : i < 60 ? 0x8F1BBCDCu : 0xCA62C1D6u;
        uint32_t t = tt_sha1_rotl(a, 5) + f + e + k + w[i];
        e = d;
        d = c;
        c = tt_sha1_rotl(b, 30);
        b = a;
        a = t;
    }
    h[0] += a, h[1] += b, h[2] += c, h[3] += d, h[4] += e;
}

static void tt_sha1(const uint8_t *data, int64_t n, uint8_t out[20]) {
    uint32_t h[5] = {0x67452301u, 0xEFCDAB89u, 0x98BADCFEu, 0x10325476u, 0xC3D2E1F0u};
    int64_t padded = (n + 9 + 63) / 64 * 64;
    uint8_t *buf = tt_alloc((size_t)tt_size(0, padded, 1));
    memset(buf, 0, (size_t)padded);
    if (n) memcpy(buf, data, (size_t)n);
    buf[n] = 0x80;
    for (int i = 0; i < 8; i++) buf[padded - 1 - i] = (uint8_t)(((uint64_t)n * 8) >> (8 * i));
    for (int64_t at = 0; at < padded; at += 64) tt_sha1_block(h, buf + at);
    for (int i = 0; i < 20; i++) out[i] = (uint8_t)(h[i / 4] >> (24 - 8 * (i % 4)));
    tt_free(buf);
}

static tt_UUID tt_uuid5(tt_UUID ns, tt_str *name) {
    tt_UUID u = {{0}};
    uint8_t *data = tt_alloc((size_t)tt_size(16, name->len, 1)), digest[20];
    memcpy(data, ns.b, 16);
    if (name->len) memcpy(data + 16, name->ptr, (size_t)name->len);
    tt_sha1(data, 16 + name->len, digest);
    tt_free(data);
    memcpy(u.b, digest, 16);
    tt_uuid_stamp(&u, 0x50);
    return u;
}

static tt_UUID tt_uuid_namespace(int64_t which) {
    tt_UUID u = {{0x6b, 0xa7, 0xb8, 0x10, 0x9d, 0xad, 0x11, 0xd1, 0x80, 0xb4, 0x00, 0xc0, 0x4f, 0xd4, 0x30, 0xc8}};
    u.b[3] = (uint8_t)(0x10 + (which == 3 ? 4 : which));
    return u;
}
