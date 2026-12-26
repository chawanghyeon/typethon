static bool tt_utf8_second(unsigned char c, unsigned char d) {
    if (!tt_is_continuation(d)) return false;
    return c == 0xE0 ? d >= 0xA0 : c == 0xED ? d < 0xA0 : c == 0xF0 ? d >= 0x90 : c != 0xF4 || d < 0x90;
}

static bool tt_utf8_step(const unsigned char *s, int64_t n, int64_t i, int64_t *end, const char **why) {
    unsigned char c = s[i];
    int64_t need = c < 0xE0 ? 2 : c < 0xF0 ? 3 : 4, left = n - i;
    *end = i + 1;
    *why = "invalid continuation byte";
    if (c < 0x80) return true;
    if (c < 0xC2 || c > 0xF4) {
        *why = "invalid start byte";
        return false;
    }
    if (left >= 2 && !tt_utf8_second(c, s[i + 1])) return false;
    if (left >= 3 && need >= 3 && !tt_is_continuation(s[i + 2])) {
        *end = i + 2;
        return false;
    }
    if (left >= 4 && need == 4 && !tt_is_continuation(s[i + 3])) {
        *end = i + 3;
        return false;
    }
    if (left < need) {
        *end = n;
        *why = "unexpected end of data";
        return false;
    }
    *end = i + need;
    return true;
}

static int64_t tt_ascii_end(const char *p, int64_t n, int64_t i) {
    for (; i + 32 <= n; i += 32) {
        uint64_t w[4];
        memcpy(w, p + i, sizeof w);
        if ((w[0] | w[1] | w[2] | w[3]) & tt_swar_fill(0x80)) break;
    }
    while (i < n && (unsigned char)p[i] < 0x80) i++;
    return i;
}

static int64_t tt_utf8_broken(const char *p, int64_t n, int64_t i, int64_t *end, const char **why) {
    for (i = tt_ascii_end(p, n, i); i < n; i = tt_ascii_end(p, n, *end))
        if (!tt_utf8_step((const unsigned char *)p, n, i, end, why)) return i;
    return n;
}

static int64_t tt_utf8_mend(char *into, const char *p, int64_t n) {
    int64_t at = 0, end = 0, i = 0;
    const char *why = "";
    for (; i < n; i = end) {
        int64_t bad = tt_utf8_broken(p, n, i, &end, &why);
        memcpy(into + at, p + i, (size_t)(bad - i));
        at += bad - i;
        if (bad == n) break;
        memcpy(into + at, "\xEF\xBF\xBD", 3);
        at += 3;
    }
    return at;
}
