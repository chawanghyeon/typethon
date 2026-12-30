static int64_t tt_bytes_val;
static int64_t tt_bytes_ser;

static int tt_json_b64_digit(unsigned char c, bool urlsafe) {
    if (c >= 'A' && c <= 'Z') return c - 'A';
    if (c >= 'a' && c <= 'z') return c - 'a' + 26;
    if (c >= '0' && c <= '9') return c - '0' + 52;
    if (c == (urlsafe ? '-' : '+')) return 62;
    if (c == (urlsafe ? '_' : '/')) return 63;
    return -1;
}

static bool tt_b64_bad(char *why, size_t cap, const char *what, int64_t at, unsigned char byte) {
    snprintf(why, cap, "Invalid %s %u, offset %lld.", what, (unsigned)byte, (long long)at);
    return false;
}

static bool tt_b64_tail(const char *s, int64_t at, int64_t n, bool urlsafe, tt_text *out, char *why, size_t cap) {
    int morsels = 0, pads = 0;
    int64_t first_pad = 0;
    unsigned char m[4] = {0}, last = 0;
    for (int64_t i = at; i < n; i++) {
        unsigned char b = (unsigned char)s[i];
        int64_t k = i - at;
        if (b == '=') {
            if (k < 2) return tt_b64_bad(why, cap, "symbol", pads > 0 ? at + first_pad : i, b);
            if (pads == 0) first_pad = k;
            pads++;
            continue;
        }
        if (pads > 0) return tt_b64_bad(why, cap, "symbol", at + first_pad, '=');
        int d = tt_json_b64_digit(b, urlsafe);
        if (d < 0) return tt_b64_bad(why, cap, "symbol", i, b);
        last = b;
        m[morsels++] = (unsigned char)d;
    }
    if (morsels == 1) {
        snprintf(why, cap, "Invalid input length: %lld", (long long)(at + morsels));
        return false;
    }
    if ((morsels == 2 && (m[1] & 0x0f)) || (morsels == 3 && (m[2] & 0x03))) {
        char bits[9];
        for (int k = 0; k < 8; k++) bits[k] = (char)('0' + (m[morsels - 1] >> (7 - k) & 1));
        bits[8] = 0;
        snprintf(why, cap, "Invalid last symbol 0x%02x ('%c') at offset %lld, decoded as 0b%s.", (unsigned)last, last,
                 (long long)(at + morsels - 1), bits);
        return false;
    }
    char b[3] = {(char)(m[0] << 2 | m[1] >> 4), (char)(m[1] << 4 | m[2] >> 2), (char)(m[2] << 6 | m[3])};
    if (morsels > 0) tt_text_put(out, b, (size_t)morsels - 1);
    return true;
}

static bool tt_b64_decode(const char *s, int64_t n, bool urlsafe, tt_text *out, char *why, size_t cap) {
    int64_t rem = n % 4, quads = n - rem;
    if (rem == 0 && quads >= 4) quads -= 4;
    if (rem == 1 && s[n - 1] != '=' && tt_json_b64_digit((unsigned char)s[n - 1], urlsafe) < 0)
        return tt_b64_bad(why, cap, "symbol", n - 1, (unsigned char)s[n - 1]);
    for (int64_t i = 0; i < quads; i += 4) {
        uint32_t acc = 0;
        for (int k = 0; k < 4; k++) {
            int d = tt_json_b64_digit((unsigned char)s[i + k], urlsafe);
            if (d < 0) return tt_b64_bad(why, cap, "symbol", i + k, (unsigned char)s[i + k]);
            acc = acc << 6 | (uint32_t)d;
        }
        char b[3] = {(char)(acc >> 16), (char)(acc >> 8), (char)acc};
        tt_text_put(out, b, 3);
    }
    return tt_b64_tail(s, quads, n, urlsafe, out, why, cap);
}

static void tt_b64_encode(tt_text *out, const char *s, int64_t n) {
    static const char table[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
    for (int64_t i = 0; i < n; i += 3) {
        uint32_t a = (unsigned char)s[i], b = i + 1 < n ? (unsigned char)s[i + 1] : 0, c = i + 2 < n ? (unsigned char)s[i + 2] : 0;
        uint32_t acc = a << 16 | b << 8 | c;
        char q[4] = {table[acc >> 18], table[acc >> 12 & 63], i + 1 < n ? table[acc >> 6 & 63] : '=', i + 2 < n ? table[acc & 63] : '='};
        tt_text_put(out, q, 4);
    }
}

static bool tt_bytes_from_base64(tt_json *node, tt_bytes *out, tt_errors *e, const tt_loc *loc) {
    char why[96], again[96];
    tt_text got = {0};
    bool ok = tt_b64_decode(node->ptr, node->len, true, &got, why, sizeof why);
    if (!ok) {
        got.len = 0;
        ok = tt_b64_decode(node->ptr, node->len, false, &got, again, sizeof again);
    }
    if (ok) {
        *out = tt_bytes_new(got.ptr ? got.ptr : "", (int64_t)got.len);
        tt_free(got.ptr);
        return true;
    }
    tt_free(got.ptr);
    tt_text ctx = {0};
    tt_json_puts(&ctx, "{\"encoding\":\"base64\",\"encoding_error\":");
    tt_json_quote(&ctx, why);
    tt_json_puts(&ctx, "}");
    tt_text_put(&ctx, "", 1);
    tt_errors_addf(e, "bytes_invalid_encoding", loc, node, ctx.ptr, "Data should be valid base64: %s", why);
    tt_free(ctx.ptr);
    return false;
}

static bool tt_json_read_bytes(tt_json *node, tt_bytes *out, tt_errors *e, const tt_loc *loc) {
    if (node->kind != TT_JSON_STR) return tt_nat_fail(e, "bytes_type", loc, node, "Input should be a valid bytes", NULL);
    if (!e->json_mode) tt_v_floor(e, TT_LAX);
    if (tt_bytes_val == 1) return tt_bytes_from_base64(node, out, e, loc);
    *out = tt_bytes_new(node->ptr, node->len);
    return true;
}

static void tt_json_write_bytes(tt_text *out, tt_bytes *v) {
    if (tt_bytes_ser == 1) {
        tt_text_put(out, "\"", 1);
        tt_b64_encode(out, v->ptr, v->len);
        tt_text_put(out, "\"", 1);
        return;
    }
    if (!tt_json_utf8_valid(v->ptr, v->len)) {
        tt_raise(TT_VALUE_ERROR, "invalid utf-8 sequence in bytes", 0);
        return;
    }
    tt_json_put_str(out, v->ptr, v->len);
}

static bool tt_text_read_bytes(tt_str *text, tt_bytes *out, tt_errors *e, const tt_loc *loc) {
    tt_json n = tt_v_text_node(text);
    return tt_json_read_bytes(&n, out, e, loc);
}
