#define TT_UCD_SYLLABLES 11172

static int64_t tt_ucd_spread_syllable(uint32_t s, uint32_t *out) {
    int64_t n = s % 28 ? 3 : 2;
    if (!out) return n;
    out[0] = 0x1100 + s / 588;
    out[1] = 0x1161 + s % 588 / 28;
    if (n == 3) out[2] = 0x11A7 + s % 28;
    return n;
}

static int64_t tt_ucd_spread(uint32_t c, bool compat, uint32_t *out) {
    if (c - 0xAC00U < TT_UCD_SYLLABLES) return tt_ucd_spread_syllable(c - 0xAC00U, out);
    int64_t rows = TT_LEN(tt_ucd_spreads) / 3, i = c < 0xA0 ? rows : tt_lower_bound(tt_ucd_spreads, rows, 3, c);
    bool held = i < rows && tt_ucd_spreads[3 * i] == c;
    uint32_t span = held ? tt_ucd_spreads[3 * i + (compat ? 2 : 1)] : 0;
    int64_t n = span & 0xFF;
    if (n && out) memcpy(out, tt_ucd_spread_codes + (span >> 8), (size_t)n * sizeof *out);
    if (!n && out) *out = c;
    return n ? n : 1;
}

static void tt_ucd_reorder(uint32_t *codes, int64_t n) {
    for (int64_t i = 1; i < n; i++) {
        uint32_t c = codes[i];
        int64_t own = tt_ucd_combining(c, 0), j = i;
        while (own && j > 0 && tt_ucd_combining(codes[j - 1], 0) > own) {
            codes[j] = codes[j - 1];
            j--;
        }
        codes[j] = c;
    }
}

static uint32_t tt_ucd_pair(uint32_t a, uint32_t b) {
    if (a - 0x1100U < 19 && b - 0x1161U < 21) return 0xAC00U + ((a - 0x1100U) * 21 + (b - 0x1161U)) * 28;
    if (a - 0xAC00U < TT_UCD_SYLLABLES && (a - 0xAC00U) % 28 == 0 && b - 0x11A8U < 27) return a + (b - 0x11A7U);
    int64_t rows = TT_LEN(tt_ucd_pairs) / 3, i = tt_lower_bound(tt_ucd_pairs, rows, 3, a);
    for (; i < rows && tt_ucd_pairs[3 * i] == a; i++)
        if (tt_ucd_pairs[3 * i + 1] == b) return tt_ucd_pairs[3 * i + 2];
    return 0;
}

static int64_t tt_ucd_compose(uint32_t *codes, int64_t n) {
    int64_t starter = -1, last = 0, kept = 0;
    for (int64_t i = 0; i < n; i++) {
        uint32_t c = codes[i];
        int64_t own = tt_ucd_combining(c, 0);
        bool meets = starter >= 0 && (starter == kept - 1 || last < own);
        uint32_t made = meets ? tt_ucd_pair(codes[starter], c) : 0;
        if (made) {
            codes[starter] = made;
            continue;
        }
        if (own == 0) starter = kept;
        codes[kept++] = c;
        last = own;
    }
    return kept;
}

static int64_t tt_ucd_write(char *at, uint32_t c) {
    int more = c < 0x80 ? 0 : c < 0x800 ? 1 : c < 0x10000 ? 2 : 3;
    for (int k = more; k > 0; k--, c >>= 6) at[k] = (char)(0x80 | (c & 0x3F));
    at[0] = (char)((more ? (0xF00U >> (more + 1)) & 0xF0U : 0) | c);
    return more + 1;
}

static tt_str tt_ucd_text_of(const uint32_t *codes, int64_t n) {
    char *text = tt_alloc((size_t)tt_size(0, n, 4));
    int64_t length = 0;
    for (int64_t i = 0; i < n; i++) length += tt_ucd_write(text + length, codes[i]);
    tt_str made = tt_str_known(text, length, n);
    tt_free(text);
    return made;
}

static tt_str tt_ucd_normalize(tt_str *s, bool compat, bool compose, int line) {
    (void)line;
    if (s->len == s->chars) return tt_copy_str(s);
    int64_t n = 0, w;
    for (int64_t b = 0; b < s->len; b += w) n += tt_ucd_spread(tt_char_at(s, b, &w), compat, NULL);
    uint32_t *codes = tt_alloc((size_t)tt_size(0, n, sizeof(uint32_t)));
    n = 0;
    for (int64_t b = 0; b < s->len; b += w) {
        uint32_t c = tt_char_at(s, b, &w);
        n += tt_ucd_spread(c, compat, codes + n);
    }
    tt_ucd_reorder(codes, n);
    if (compose) n = tt_ucd_compose(codes, n);
    tt_str made = tt_ucd_text_of(codes, n);
    tt_free(codes);
    return made;
}
