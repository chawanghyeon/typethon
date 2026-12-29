static const uint16_t tt_cp1252[32] = {
    0x20AC, 0,      0x201A, 0x0192, 0x201E, 0x2026, 0x2020, 0x2021, 0x02C6, 0x2030, 0x0160,
    0x2039, 0x0152, 0,      0x017D, 0,      0,      0x2018, 0x2019, 0x201C, 0x201D, 0x2022,
    0x2013, 0x2014, 0x02DC, 0x2122, 0x0161, 0x203A, 0x0153, 0,      0x017E, 0x0178,
};

static int tt_cp1252_byte(uint32_t c) {
    if (c < 0x80 || (c >= 0xA0 && c < 0x100)) return (int)c;
    for (int i = 0; i < 32; i++) {
        if (c && tt_cp1252[i] == c) return 0x80 + i;
    }
    return -1;
}

static void tt_put_code_point(tt_text *out, uint32_t c) {
    char p[4];
    size_t n = c < 0x80 ? 1 : c < 0x800 ? 2 : c < 0x10000 ? 3 : 4;
    for (size_t i = n - 1; i > 0; i--, c >>= 6) p[i] = (char)(0x80 | (c & 0x3F));
    p[0] = (char)(n == 1 ? c : (0xF00U >> n & 0xFF) | c);
    tt_text_put(out, p, n);
}

static uint32_t tt_utf16_unit(tt_bytes *s, int64_t i, bool big) {
    unsigned char a = (unsigned char)s->ptr[i], b = (unsigned char)s->ptr[i + 1];
    return big ? (uint32_t)(a << 8 | b) : (uint32_t)(b << 8 | a);
}

static bool tt_utf16_step(tt_bytes *s, int64_t i, bool big, int64_t *end, uint32_t *c, const char **why) {
    *end = s->len;
    *why = "truncated data";
    if (s->len - i < 2) return false;
    uint32_t first = tt_utf16_unit(s, i, big);
    *end = i + 2;
    *c = first;
    if (first < 0xD800 || first > 0xDFFF) return true;
    *why = "illegal encoding";
    if (first > 0xDBFF) return false;
    if (s->len - i < 4) {
        *end = s->len;
        *why = "unexpected end of data";
        return false;
    }
    uint32_t second = tt_utf16_unit(s, i + 2, big);
    *why = "illegal UTF-16 surrogate";
    if (second < 0xDC00 || second > 0xDFFF) return false;
    *end = i + 4;
    *c = 0x10000 + ((first - 0xD800) << 10) + (second - 0xDC00);
    return true;
}

static bool tt_cp1252_step(tt_bytes *s, int64_t i, int64_t *end, uint32_t *c, const char **why) {
    unsigned char byte = (unsigned char)s->ptr[i];
    *end = i + 1;
    *why = "character maps to <undefined>";
    *c = byte >= 0x80 && byte < 0xA0 ? tt_cp1252[byte - 0x80] : byte;
    return *c || !byte;
}

static int64_t tt_codec_found(tt_bytes *s, int64_t codec, int64_t *skipped) {
    if (codec == TT_UTF8_SIG_CODEC) {
        *skipped = s->len >= 3 && memcmp(s->ptr, "\xEF\xBB\xBF", 3) == 0 ? 3 : 0;
        return TT_UTF8_CODEC;
    }
    if (codec != TT_UTF16_CODEC) return codec;
    uint32_t mark = s->len >= 2 ? tt_utf16_unit(s, 0, false) : 0;
    *skipped = mark == 0xFEFF || mark == 0xFFFE ? 2 : 0;
    return mark == 0xFFFE ? TT_UTF16_BE_CODEC : TT_UTF16_LE_CODEC;
}

static tt_str tt_coded_decode(tt_bytes *s, int64_t named, int64_t errors, int line) {
    int64_t skipped = 0, end = 0, codec = tt_codec_found(s, named, &skipped);
    if (codec <= TT_LATIN1_CODEC) {
        tt_bytes rest = {.ptr = s->ptr + skipped, .len = s->len - skipped};
        return tt_bytes_decode(&rest, codec, errors, line);
    }
    tt_text out = {0};
    for (int64_t at = skipped; at < s->len; at = end) {
        uint32_t c = 0;
        const char *why = "";
        bool big = codec == TT_UTF16_BE_CODEC;
        bool fits = codec == TT_CP1252_CODEC ? tt_cp1252_step(s, at, &end, &c, &why)
                                             : tt_utf16_step(s, at, big, &end, &c, &why);
        if (!fits && errors == TT_STRICT_ERRORS) {
            tt_free(out.ptr);
            tt_decode_error(s, codec, at, end, why, line);
            return tt_no_str();
        }
        if (fits) tt_put_code_point(&out, c);
        else tt_decode_shown(&out, s, at, end, errors);
    }
    return tt_text_str(&out);
}

static void tt_put_utf16(tt_text *out, uint32_t c, bool big) {
    char low = (char)(c & 0xFF), high = (char)(c >> 8);
    char pair[2] = {big ? high : low, big ? low : high};
    tt_text_put(out, pair, 2);
}

static void tt_encode_utf16(tt_text *out, tt_str *s, bool big) {
    for (int64_t b = 0, w = 0; b < s->len; b += w) {
        uint32_t c = tt_char_at(s, b, &w);
        if (c >= 0x10000) tt_put_utf16(out, 0xD800 + ((c - 0x10000) >> 10), big);
        tt_put_utf16(out, c >= 0x10000 ? 0xDC00 + ((c - 0x10000) & 0x3FF) : c, big);
    }
}

static bool tt_encode_cp1252(tt_text *out, tt_str *s, int64_t errors, int line) {
    for (int64_t b = 0, w = 0, index = 0; b < s->len; index++, b += w) {
        int byte = tt_cp1252_byte(tt_char_at(s, b, &w));
        if (byte >= 0) {
            char one = (char)byte;
            tt_text_put(out, &one, 1);
        } else if (errors != TT_STRICT_ERRORS) {
            tt_encode_put(out, s, b, b + w, errors);
        } else {
            int64_t count = 1, at = b + w, more = 0;
            for (; at < s->len && tt_cp1252_byte(tt_char_at(s, at, &more)) < 0; at += more) count++;
            tt_encode_error(s, TT_CP1252_CODEC, b, index, count, line);
            return false;
        }
    }
    return true;
}

static tt_bytes tt_coded_encode(tt_str *s, int64_t codec, int64_t errors, int line) {
    if (codec <= TT_LATIN1_CODEC) return tt_str_encode(s, codec, errors, line);
    tt_text out = {0};
    if (codec == TT_UTF16_CODEC) tt_put_utf16(&out, 0xFEFF, false);
    if (codec == TT_UTF8_SIG_CODEC) {
        tt_text_put(&out, "\xEF\xBB\xBF", 3);
        tt_text_put(&out, s->ptr, (size_t)s->len);
    } else if (codec != TT_CP1252_CODEC) {
        tt_encode_utf16(&out, s, codec == TT_UTF16_BE_CODEC);
    } else if (!tt_encode_cp1252(&out, s, errors, line)) {
        tt_free(out.ptr);
        return tt_no_str();
    }
    return tt_text_bytes(&out);
}

static tt_file tt_file_coded(tt_file f, int64_t codec, int64_t errors) {
    f.errors = errors;
    f.codec = codec;
    if (codec == TT_UTF8_CODEC) return f;
    f.decode = tt_coded_decode;
    f.encode = tt_coded_encode;
    return f;
}
