static const int64_t tt_uuid_groups[5] = {8, 4, 4, 4, 12};

static tt_UUID tt_uuid_from_digits(const char *p, int64_t n) {
    tt_UUID u = {{0}};
    int at = 0;
    for (int64_t i = 0; i < n; i++) {
        int d = tt_hex_digit((unsigned char)p[i]);
        if (d < 0) continue;
        u.b[at / 2] = (uint8_t)(at % 2 ? u.b[at / 2] | d : d << 4);
        at++;
    }
    return u;
}

static bool tt_uuid_shape(
    const char *p, int64_t n, int64_t off, int64_t groups[5], int64_t *hyphens, char *msg, size_t cap
) {
    *hyphens = 0;
    for (int64_t i = 0; i < n; i++) {
        unsigned char c = (unsigned char)p[i];
        if (c == '-') {
            (*hyphens)++;
        } else if (tt_hex_digit(c) >= 0) {
            if (*hyphens <= 4) groups[*hyphens]++;
        } else {
            int w = c < 0x80 ? 1 : c < 0xE0 ? 2 : c < 0xF0 ? 3 : 4;
            if (i + w > n) w = (int)(n - i);
            long long at = (long long)(off + i);
            snprintf(msg, cap, "invalid character: found `%.*s` at %lld", w, p + i, at);
            return false;
        }
    }
    return true;
}

static bool tt_uuid_wrong(const int64_t groups[5], int64_t hyphens, int64_t whole, bool bare, char *msg, size_t cap) {
    int g = 0;
    while (g < 4 && groups[g] == tt_uuid_groups[g]) g++;
    long long found = (long long)(g < 4 ? groups[g] : whole - 24), want = (long long)tt_uuid_groups[g];
    if (hyphens == 0 && bare) snprintf(msg, cap, "invalid length: found %lld", (long long)whole);
    else if (hyphens != 4) snprintf(msg, cap, "invalid group count: expected 5, found %lld", hyphens + 1LL);
    else snprintf(msg, cap, "invalid group length in group %d: expected %lld, found %lld", g, want, found);
    return false;
}

static bool tt_uuid_check(tt_str *s, tt_UUID *out, char *msg, size_t cap) {
    const char *p = s->ptr;
    int64_t whole = s->len, off = 0, groups[5] = {0}, hyphens = 0;
    if (whole == 0 || whole > 45) return tt_uuid_wrong(groups, 0, whole, true, msg, cap);
    if (whole != 36 && whole >= 9 && memcmp(p, "urn:uuid:", 9) == 0) off = 9;
    else if (whole != 36 && whole >= 2 && p[0] == '{' && p[whole - 1] == '}') off = 1;
    int64_t n = whole - off - (off == 1);
    bool sized = n == 36;
    p += off;
    if (!tt_uuid_shape(p, n, sized ? 0 : off, groups, &hyphens, msg, cap)) return false;
    bool right = hyphens == 4 && sized;
    for (int g = 0; g < 5 && right; g++) right = groups[g] == tt_uuid_groups[g];
    if (!right && (hyphens != 0 || n != 32 || off != 0))
        return tt_uuid_wrong(groups, hyphens, sized ? n : whole, off == 0 && !sized, msg, cap);
    *out = tt_uuid_from_digits(p, n);
    return true;
}

static bool tt_uuid_lax(tt_str *s, tt_UUID *out, tt_errors *e, const tt_loc *loc, tt_json *input) {
    char why[160];
    tt_UUID u = {{0}};
    if (tt_uuid_check(s, &u, why, sizeof why)) {
        *out = u;
        return true;
    }
    return tt_fail_why(e, "uuid_parsing", loc, input, "Input should be a valid UUID, ", why);
}

static void tt_json_write_UUID(tt_text *out, tt_UUID *v) {
    tt_str s = tt_uuid_str(*v);
    tt_text_put(out, "\"", 1);
    tt_text_put(out, s.ptr, (size_t)s.len);
    tt_text_put(out, "\"", 1);
    tt_drop_str(&s);
}

static bool tt_json_read_UUID(tt_json *node, tt_UUID *out, tt_errors *e, const tt_loc *loc) {
    node = tt_json_opened(node, "UUID");
    if (node->kind == TT_JSON_UUID) {
        *out = tt_uuid_from_digits(node->ptr, node->len);
        return true;
    }
    if (node->kind == TT_JSON_STR) {
        tt_str text = tt_json_text(node);
        return tt_uuid_lax(&text, out, e, loc, node);
    }
    const char *msg = "UUID input should be a string, bytes or UUID object";
    return tt_nat_fail(e, "uuid_type", loc, node, msg, NULL);
}

static bool tt_text_read_UUID(tt_str *text, tt_UUID *out, tt_errors *e, const tt_loc *loc) {
    return tt_uuid_lax(text, out, e, loc, NULL);
}
