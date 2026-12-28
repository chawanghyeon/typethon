typedef struct {
    const uint32_t *p;
    int64_t n;
} tt_es;

typedef struct {
    void **blocks;
    int64_t count, cap;
    tt_text why;
} tt_eml;

static void *tt_eml_take(tt_eml *x, size_t bytes) {
    if (x->count == x->cap) {
        x->cap = x->cap ? x->cap * 2 : 16;
        x->blocks = tt_realloc(x->blocks, (size_t)tt_size(0, x->cap, (int64_t)sizeof(void *)));
    }
    void *p = tt_alloc(bytes);
    x->blocks[x->count++] = p;
    return p;
}

static void tt_eml_release(tt_eml *x) {
    for (int64_t i = 0; i < x->count; i++) tt_free(x->blocks[i]);
    tt_free(x->blocks);
    tt_free(x->why.ptr);
    *x = (tt_eml){0};
}

static uint32_t *tt_eml_cps(tt_eml *x, int64_t count) {
    return tt_eml_take(x, (size_t)tt_size(0, count > 0 ? count : 1, (int64_t)sizeof(uint32_t)));
}

static void tt_eml_text(tt_text *t, const char *s) { tt_text_put(t, s, strlen(s)); }

__attribute__((format(printf, 2, 3))) static void tt_eml_putf(tt_text *t, const char *fmt, ...) {
    char buf[512];
    va_list args;
    va_start(args, fmt);
    int written = vsnprintf(buf, sizeof buf, fmt, args);
    va_end(args);
    if (written >= (int)sizeof buf) written = (int)sizeof buf - 1;
    if (written > 0) tt_text_put(t, buf, (size_t)written);
}

static void tt_eml_mark(tt_text *t, bool on) {
    if (on) tt_text_put(t, "\"", 1);
}

static void tt_eml_utf8(tt_text *t, uint32_t c) {
    char b[4];
    size_t n = 1;
    if (c < 0x80) {
        b[0] = (char)c;
    } else if (c < 0x800) {
        b[0] = (char)(0xC0 | (c >> 6));
        b[1] = (char)(0x80 | (c & 0x3F));
        n = 2;
    } else if (c < 0x10000) {
        b[0] = (char)(0xE0 | (c >> 12));
        b[1] = (char)(0x80 | ((c >> 6) & 0x3F));
        b[2] = (char)(0x80 | (c & 0x3F));
        n = 3;
    } else {
        b[0] = (char)(0xF0 | (c >> 18));
        b[1] = (char)(0x80 | ((c >> 12) & 0x3F));
        b[2] = (char)(0x80 | ((c >> 6) & 0x3F));
        b[3] = (char)(0x80 | (c & 0x3F));
        n = 4;
    }
    tt_text_put(t, b, n);
}

static void tt_eml_put_es(tt_text *t, tt_es s) {
    for (int64_t i = 0; i < s.n; i++) tt_eml_utf8(t, s.p[i]);
}

static int64_t tt_eml_utf8_len(tt_es s) {
    int64_t n = 0;
    for (int64_t i = 0; i < s.n; i++) n += s.p[i] < 0x80 ? 1 : s.p[i] < 0x800 ? 2 : s.p[i] < 0x10000 ? 3 : 4;
    return n;
}

static tt_es tt_eml_decode(tt_eml *x, const char *p, int64_t n) {
    uint32_t *out = tt_eml_cps(x, n);
    int64_t k = 0;
    for (int64_t i = 0; i < n;) {
        int64_t w = tt_utf8_width((unsigned char)p[i]);
        if (w > n - i) w = n - i;
        out[k++] = tt_utf8_decode(p + i, w);
        i += w;
    }
    return (tt_es){out, k};
}

static uint32_t tt_eml_flags(uint32_t c) {
    int64_t lo = 0, hi = TT_EMAIL_RUNS;
    while (hi - lo > 1) {
        int64_t mid = (lo + hi) / 2;
        if (tt_email_runs[2 * mid] <= c) lo = mid;
        else hi = mid;
    }
    return tt_email_runs[2 * lo + 1];
}

static bool tt_eml_is_space(uint32_t c) { return (tt_eml_flags(c) & 16) != 0; }

static bool tt_eml_is_word(uint32_t c) { return c == '_' || (tt_eml_flags(c) & 8) != 0; }

static bool tt_eml_ascii_alnum(uint32_t c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9');
}

static bool tt_eml_atext(uint32_t c) {
    return c > 0 && c < 0x80 && (tt_eml_ascii_alnum(c) || strchr("_!#$%&'*+-/=?^`{|}~", (int)c) != NULL);
}

static bool tt_eml_atext_intl(uint32_t c) { return c >= 0x80 || tt_eml_atext(c); }

static bool tt_eml_dot_atom(tt_es s, bool intl) {
    bool inside = false;
    for (int64_t i = 0; i < s.n; i++) {
        uint32_t c = s.p[i];
        if (c == '.') {
            if (!inside) return false;
            inside = false;
        } else if (intl ? tt_eml_atext_intl(c) : tt_eml_atext(c)) {
            inside = true;
        } else {
            return false;
        }
    }
    return inside;
}

static bool tt_eml_hostname(tt_es s) {
    int64_t start = 0;
    if (s.n == 0) return false;
    for (int64_t i = 0; i <= s.n; i++) {
        if (i < s.n && s.p[i] != '.') continue;
        if (i == start || !tt_eml_ascii_alnum(s.p[start]) || !tt_eml_ascii_alnum(s.p[i - 1])) return false;
        for (int64_t j = start; j < i; j++)
            if (!tt_eml_ascii_alnum(s.p[j]) && s.p[j] != '-') return false;
        start = i + 1;
    }
    return true;
}

static bool tt_eml_host_char(uint32_t c) { return tt_eml_ascii_alnum(c) || c == '-' || c == '.' || c >= 0x80; }

static const struct {
    uint32_t c;
    const char *name;
} tt_eml_names[] = {
    {0x20, "SPACE"},
    {0xA0, "NO-BREAK SPACE"},
    {0xAD, "SOFT HYPHEN"},
    {0x2002, "EN SPACE"},
    {0x2003, "EM SPACE"},
    {0x2009, "THIN SPACE"},
    {0x200B, "ZERO WIDTH SPACE"},
    {0x200C, "ZERO WIDTH NON-JOINER"},
    {0x200D, "ZERO WIDTH JOINER"},
    {0x200E, "LEFT-TO-RIGHT MARK"},
    {0x200F, "RIGHT-TO-LEFT MARK"},
    {0x2028, "LINE SEPARATOR"},
    {0x2029, "PARAGRAPH SEPARATOR"},
    {0x202A, "LEFT-TO-RIGHT EMBEDDING"},
    {0x202B, "RIGHT-TO-LEFT EMBEDDING"},
    {0x202C, "POP DIRECTIONAL FORMATTING"},
    {0x202D, "LEFT-TO-RIGHT OVERRIDE"},
    {0x202E, "RIGHT-TO-LEFT OVERRIDE"},
    {0x202F, "NARROW NO-BREAK SPACE"},
    {0x2060, "WORD JOINER"},
    {0x3000, "IDEOGRAPHIC SPACE"},
    {0xFEFF, "ZERO WIDTH NO-BREAK SPACE"},
};

static void tt_eml_show(tt_text *out, uint32_t c) {
    if (c == '\\') {
        tt_text_put(out, "\"\\\"", 3);
        return;
    }
    if ((tt_eml_flags(c) & 7) == 1) {
        char quote = c == '\'' ? '"' : '\'';
        tt_text_put(out, &quote, 1);
        tt_eml_utf8(out, c);
        tt_text_put(out, &quote, 1);
        return;
    }
    for (size_t i = 0; i < sizeof tt_eml_names / sizeof tt_eml_names[0]; i++) {
        if (tt_eml_names[i].c == c) {
            tt_eml_text(out, tt_eml_names[i].name);
            return;
        }
    }
    if (c < 0xFFFF) tt_eml_putf(out, "U+%04X", (unsigned)c);
    else tt_eml_putf(out, "U+%08X", (unsigned)c);
}

static int tt_eml_cmp_text(const void *a, const void *b) {
    const tt_text *l = a, *r = b;
    size_t n = l->len < r->len ? l->len : r->len;
    int c = memcmp(l->ptr, r->ptr, n);
    return c ? c : (l->len > r->len) - (l->len < r->len);
}

static int tt_eml_cmp_cp(const void *a, const void *b) {
    uint32_t l = *(const uint32_t *)a, r = *(const uint32_t *)b;
    return (l > r) - (l < r);
}

static void tt_eml_list(tt_eml *x, tt_text *out, const uint32_t *chars, int64_t n, bool by_text) {
    uint32_t *set = tt_eml_cps(x, n);
    int64_t k = 0;
    for (int64_t i = 0; i < n; i++) {
        bool seen = false;
        for (int64_t j = 0; j < k && !seen; j++) seen = set[j] == chars[i];
        if (!seen) set[k++] = chars[i];
    }
    qsort(set, (size_t)k, sizeof *set, tt_eml_cmp_cp);
    tt_text *shown = tt_eml_take(x, (size_t)tt_size(0, k ? k : 1, (int64_t)sizeof(tt_text)));
    for (int64_t i = 0; i < k; i++) {
        shown[i] = (tt_text){0};
        tt_eml_show(&shown[i], set[i]);
    }
    if (by_text) qsort(shown, (size_t)k, sizeof *shown, tt_eml_cmp_text);
    for (int64_t i = 0; i < k; i++) {
        if (i) tt_text_put(out, ", ", 2);
        tt_text_put(out, shown[i].ptr, shown[i].len);
        tt_free(shown[i].ptr);
    }
}

static bool tt_eml_fail(tt_eml *x, const char *message) {
    tt_eml_text(&x->why, message);
    return false;
}

static bool tt_eml_fail_list(tt_eml *x, const char *head, const uint32_t *chars, int64_t n, bool by_text) {
    tt_eml_text(&x->why, head);
    tt_eml_list(x, &x->why, chars, n, by_text);
    tt_text_put(&x->why, ".", 1);
    return false;
}

static bool tt_eml_template(tt_eml *x, const char *template, const char *word) {
    const char *hole = strstr(template, "{}");
    tt_text_put(&x->why, template, (size_t)(hole - template));
    tt_eml_text(&x->why, word);
    tt_eml_text(&x->why, hole + 2);
    return false;
}

static const char *tt_eml_reason(int64_t length, int64_t limit, char *buf, size_t size) {
    int64_t diff = length - limit;
    snprintf(buf, size, "(%lld character%s too many)", (long long)diff, diff > 1 ? "s" : "");
    return buf;
}

static bool tt_eml_unsafe(tt_eml *x, tt_es s, bool allow_space) {
    uint32_t *bad = tt_eml_cps(x, s.n);
    int64_t k = 0;
    for (int64_t i = 0; i < s.n; i++) {
        uint32_t kind = tt_eml_flags(s.p[i]) & 7;
        bool unsafe = kind == 2 ? i == 0 : kind == 3 ? !allow_space : kind != 1;
        if (unsafe) bad[k++] = s.p[i];
    }
    if (k == 0) return true;
    return tt_eml_fail_list(x, "The email address contains unsafe characters: ", bad, k, false);
}

static bool tt_eml_dotted(tt_eml *x, tt_es s, const char *start, const char *end, bool host) {
    if (s.n && s.p[s.n - 1] == '.') return tt_eml_template(x, end, "period");
    if (s.n && s.p[0] == '.') return tt_eml_template(x, start, "period");
    for (int64_t i = 0; i + 1 < s.n; i++)
        if (s.p[i] == '.' && s.p[i + 1] == '.') return tt_eml_fail(x, "An email address cannot have two periods in a row.");
    if (!host) return true;
    if (s.n && s.p[s.n - 1] == '-') return tt_eml_template(x, end, "hyphen");
    if (s.n && s.p[0] == '-') return tt_eml_template(x, start, "hyphen");
    for (int64_t i = 0; i + 1 < s.n; i++)
        if ((s.p[i] == '.' && s.p[i + 1] == '-') || (s.p[i] == '-' && s.p[i + 1] == '.'))
            return tt_eml_fail(x, "An email address cannot have a period and a hyphen next to each other.");
    return true;
}

static bool tt_eml_local(tt_eml *x, tt_es local, bool quoted, bool *ascii) {
    const char *at_start = "An email address cannot start with a {}.";
    const char *at_end = "An email address cannot have a {} immediately before the @-sign.";
    *ascii = true;
    if (local.n == 0) return tt_eml_fail(x, "There must be something before the @-sign.");
    if (tt_eml_dot_atom(local, false)) return true;
    uint32_t *bad = tt_eml_cps(x, local.n);
    int64_t k = 0;
    int valid = 0;
    if (tt_eml_dot_atom(local, true)) {
        valid = 1;
        *ascii = false;
    } else if (quoted) {
        for (int64_t i = 0; i < local.n; i++)
            if (local.p[i] < 0x20 || local.p[i] == 0x7F) bad[k++] = local.p[i];
        if (k) return tt_eml_fail_list(x, "The email address contains invalid characters in quotes before the @-sign: ", bad, k, true);
        for (int64_t i = 0; i < local.n; i++)
            if (local.p[i] < 32 || local.p[i] > 126) *ascii = false;
        valid = 2;
    }
    if (valid) return tt_eml_unsafe(x, local, valid == 2);
    for (int64_t i = 0; i < local.n; i++)
        if (local.p[i] != '.' && !tt_eml_atext_intl(local.p[i])) bad[k++] = local.p[i];
    if (k) return tt_eml_fail_list(x, "The email address contains invalid characters before the @-sign: ", bad, k, true);
    if (!tt_eml_dotted(x, local, at_start, at_end, false)) return false;
    return tt_eml_fail(x, "The email address contains invalid characters before the @-sign.");
}

static bool tt_eml_uts46_valid(uint32_t c) {
    if (c >= 0x80 && c <= 0x9F) return false;
    bool listed = (c >= 0x2010 && c <= 0x2060 && !(c >= 0x2024 && c <= 0x2026) && !(c >= 0x2028 && c <= 0x202E)) ||
                  c == 0xAD || c == 0x2064 || c == 0xFF0E || (c >= 0x200B && c <= 0x200D) || (c >= 0x1BCA0 && c <= 0x1BCA3);
    if (listed) return true;
    uint32_t flags = tt_eml_flags(c), kind = flags & 7;
    return !(kind == 3 || kind == 4 || kind == 6 || (flags & 32));
}

static bool tt_eml_wrapped(tt_eml *x, const char *head, tt_text *inner, const char *tail) {
    tt_eml_text(&x->why, head);
    tt_text_put(&x->why, inner->ptr, inner->len);
    tt_eml_text(&x->why, tail);
    tt_free(inner->ptr);
    *inner = (tt_text){0};
    return false;
}

static bool tt_eml_label_end(tt_es s, int64_t i) { return i == s.n || s.p[i] == '.'; }

static void tt_eml_copy(uint32_t *out, int64_t *k, tt_es s) {
    for (int64_t j = 0; j < s.n; j++) out[(*k)++] = s.p[j];
}

static bool tt_eml_too_long(tt_eml *x, const char *what, int64_t length, int64_t limit) {
    char buf[64];
    tt_eml_text(&x->why, what);
    tt_eml_text(&x->why, tt_eml_reason(length, limit, buf, sizeof buf));
    tt_text_put(&x->why, ".", 1);
    return false;
}

static bool tt_eml_scan(tt_eml *x, tt_es s, bool (*valid)(uint32_t), const char *stage) {
    uint32_t *bad = tt_eml_cps(x, s.n);
    int64_t k = 0;
    for (int64_t i = 0; i < s.n; i++)
        if (!valid(s.p[i])) bad[k++] = s.p[i];
    if (k == 0) return true;
    tt_eml_text(&x->why, "The part after the @-sign contains invalid characters");
    tt_eml_text(&x->why, stage);
    tt_text_put(&x->why, ": ", 2);
    tt_eml_list(x, &x->why, bad, k, true);
    tt_text_put(&x->why, ".", 1);
    return false;
}

#define TT_EML_OPEN 64
#define TT_EML_BESIDE 128
#define TT_EML_LEFT 256
#define TT_EML_RIGHT 512
#define TT_EML_ARABIC_DIGIT 1024
#define TT_EML_DIGIT 2048
#define TT_EML_MARK 4096
#define TT_EML_GREEK 8192
#define TT_EML_HEBREW 16384
#define TT_EML_KANA 32768

static bool tt_eml_fits_beside(tt_es label, int64_t i) {
    uint32_t c = label.p[i], before = i > 0 ? label.p[i - 1] : 0, after = i + 1 < label.n ? label.p[i + 1] : 0;
    if (c == 0xB7) return before == 'l' && after == 'l';
    if (c == 0x375) return (tt_eml_flags(after) & TT_EML_GREEK) != 0;
    if (c == 0x5F3 || c == 0x5F4) return (tt_eml_flags(before) & TT_EML_HEBREW) != 0;
    bool dot = c == 0x30FB;
    uint32_t other = c < 0x6F0 ? 0x6F0 : 0x660;
    for (int64_t j = 0; j < label.n; j++) {
        uint32_t d = label.p[j];
        if (dot ? d != c && (tt_eml_flags(d) & TT_EML_KANA) : d >= other && d < other + 10) return dot;
    }
    return !dot;
}

static bool tt_eml_one_direction(tt_es label, tt_text *why) {
    uint32_t held = 0, last = 0, digits = 0, first = tt_eml_flags(label.p[0]);
    for (int64_t i = 0; i < label.n; i++) held |= tt_eml_flags(label.p[i]);
    if (!(held & (TT_EML_RIGHT | TT_EML_ARABIC_DIGIT))) return true;
    if (!(first & (TT_EML_LEFT | TT_EML_RIGHT))) {
        tt_eml_text(why, "First codepoint in label '");
        tt_eml_put_es(why, label);
        tt_eml_text(why, "' must be directionality L, R or AL");
        return false;
    }
    bool right = (first & TT_EML_RIGHT) != 0;
    uint32_t wrong = right ? TT_EML_LEFT : TT_EML_RIGHT | TT_EML_ARABIC_DIGIT;
    for (int64_t i = 0; i < label.n; i++) {
        uint32_t flags = tt_eml_flags(label.p[i]);
        if (flags & wrong) {
            tt_eml_putf(why, "Invalid direction for codepoint at position %lld in a %s label", (long long)(i + 1),
                        right ? "right-to-left" : "left-to-right");
            return false;
        }
        if (!(flags & TT_EML_MARK)) last = flags;
        digits |= flags & (TT_EML_DIGIT | TT_EML_ARABIC_DIGIT);
        if (digits == (TT_EML_DIGIT | TT_EML_ARABIC_DIGIT)) {
            tt_eml_text(why, "Can not mix numeral types in a right-to-left label");
            return false;
        }
    }
    if (last & (TT_EML_DIGIT | (right ? TT_EML_RIGHT | TT_EML_ARABIC_DIGIT : TT_EML_LEFT))) return true;
    tt_eml_text(why, "Label ends with illegal codepoint directionality");
    return false;
}

static bool tt_eml_label_ok(tt_es label, tt_text *why) {
    if (label.n == 0) return true;
    if ((tt_eml_flags(label.p[0]) & 7) == 2) {
        tt_eml_text(why, "Label begins with an illegal combining character");
        return false;
    }
    for (int64_t i = 0; i < label.n; i++) {
        uint32_t c = label.p[i], flags = tt_eml_flags(c);
        bool beside = (flags & TT_EML_BESIDE) != 0;
        if (c < 0x80 || (flags & TT_EML_OPEN) || (beside && tt_eml_fits_beside(label, i))) continue;
        tt_eml_putf(why, beside ? "Codepoint U+%04X not allowed at position %lld in '" : "Codepoint U+%04X at position %lld of '",
                    (unsigned)c, (long long)(i + 1));
        tt_eml_put_es(why, label);
        tt_eml_text(why, beside ? "'" : "' not allowed");
        return false;
    }
    return tt_eml_one_direction(label, why);
}

static bool tt_eml_dashes(tt_eml *x, tt_es domain) {
    int64_t first = 0;
    for (int64_t i = 0; i <= domain.n; i++) {
        if (!tt_eml_label_end(domain, i)) continue;
        tt_es part = {domain.p + first, i - first};
        bool punycode = part.n >= 2 && (part.p[0] | 32) == 'x' && (part.p[1] | 32) == 'n';
        if (part.n >= 4 && part.p[2] == '-' && part.p[3] == '-' && !punycode)
            return tt_eml_fail(x, "An email address cannot have two letters followed by two dashes immediately after the @-sign or after a period, except Punycode.");
        first = i + 1;
    }
    return true;
}

static bool tt_eml_alabels(tt_eml *x, tt_es text, tt_es *ascii) {
    uint32_t *out = tt_eml_cps(x, tt_size(0, text.n + 1, 64));
    int64_t k = 0, first = 0;
    for (int64_t i = 0; i <= text.n; i++) {
        if (!tt_eml_label_end(text, i)) continue;
        tt_es label = {text.p + first, i - first};
        bool plain = true;
        for (int64_t j = 0; j < label.n; j++) plain = plain && label.p[j] < 0x80;
        if (first) out[k++] = '.';
        first = i + 1;
        if (plain) {
            tt_eml_copy(out, &k, label);
            continue;
        }
        tt_text why = {0}, puny = {0};
        if (!tt_eml_label_ok(label, &why)) return tt_eml_wrapped(x, "The part after the @-sign is invalid (", &why, ").");
        tt_wurl_puny_encode(label.p, label.n, &puny);
        bool tall = puny.len + 4 > 63;
        for (const char *q = "xn--"; *q; q++) out[k++] = (uint32_t)*q;
        for (size_t j = 0; j < puny.len; j++) out[k++] = (unsigned char)puny.ptr[j];
        tt_free(puny.ptr);
        if (tall) return tt_eml_fail(x, "The part after the @-sign is invalid (Label too long).");
    }
    *ascii = (tt_es){out, k};
    return true;
}

static bool tt_eml_contains_xn(tt_es s) {
    for (int64_t i = 0; i + 3 < s.n; i++)
        if (s.p[i] == 'x' && s.p[i + 1] == 'n' && s.p[i + 2] == '-' && s.p[i + 3] == '-') return true;
    return false;
}

static bool tt_eml_same(tt_es s, const char *name, bool fold) {
    int64_t n = (int64_t)strlen(name);
    if (s.n != n) return false;
    for (int64_t i = 0; i < n; i++) {
        uint32_t c = s.p[i] >= 'A' && s.p[i] <= 'Z' && fold ? s.p[i] + 32 : s.p[i];
        if (c != (uint32_t)name[i]) return false;
    }
    return true;
}

static bool tt_eml_ends_with(tt_es s, const char *tail) {
    int64_t n = (int64_t)strlen(tail);
    if (s.n < n) return false;
    for (int64_t i = 0; i < n; i++)
        if (s.p[s.n - n + i] != (uint32_t)tail[i]) return false;
    return true;
}

static bool tt_eml_special(tt_es ascii) {
    static const char *const names[] = {"arpa", "invalid", "local", "localhost", "onion", "test"};
    for (size_t k = 0; k < sizeof names / sizeof names[0]; k++) {
        char dotted[16];
        snprintf(dotted, sizeof dotted, ".%s", names[k]);
        if (tt_eml_same(ascii, names[k], false) || tt_eml_ends_with(ascii, dotted)) return true;
    }
    return false;
}

static const char *tt_eml_malformed(tt_es label, tt_text *decoded, char *bytes) {
    for (int64_t j = 4; j < label.n; j++) bytes[j - 4] = (char)label.p[j];
    if (label.n == 4) return "Malformed A-label, no Punycode eligible content found";
    if (label.p[label.n - 1] == '-') return "A-label must not end with a hyphen";
    return tt_wurl_puny_decode(bytes, label.n - 4, decoded) ? NULL : "Invalid A-label";
}

static bool tt_eml_decode_one(tt_eml *x, tt_es label, uint32_t *out, int64_t *k) {
    tt_text decoded = {0}, note = {0};
    const char *why = tt_eml_malformed(label, &decoded, tt_eml_take(x, (size_t)label.n));
    if (why) {
        tt_free(decoded.ptr);
        tt_eml_text(&note, why);
        return tt_eml_wrapped(x, "The part after the @-sign is not valid IDNA (", &note, ").");
    }
    tt_es part = tt_eml_decode(x, decoded.ptr, (int64_t)decoded.len);
    tt_free(decoded.ptr);
    if (!tt_eml_label_ok(part, &note)) return tt_eml_wrapped(x, "The part after the @-sign is not valid IDNA (", &note, ").");
    tt_eml_copy(out, k, part);
    return true;
}

static bool tt_eml_decode_labels(tt_eml *x, tt_es ascii, tt_es *unicode) {
    uint32_t *out = tt_eml_cps(x, tt_size(0, ascii.n + 1, 64));
    int64_t k = 0, first = 0;
    for (int64_t i = 0; i <= ascii.n; i++) {
        if (!tt_eml_label_end(ascii, i)) continue;
        tt_es label = {ascii.p + first, i - first};
        if (first) out[k++] = '.';
        first = i + 1;
        bool coded = label.n >= 4 && label.p[0] == 'x' && label.p[1] == 'n' && label.p[2] == '-' && label.p[3] == '-';
        if (!coded) tt_eml_copy(out, &k, label);
        else if (!tt_eml_decode_one(x, label, out, &k)) return false;
    }
    *unicode = (tt_es){out, k};
    return true;
}

static tt_es tt_eml_mapped(tt_eml *x, tt_es dom) {
    tt_text text = {0};
    tt_eml_put_es(&text, dom);
    tt_str made = tt_wurl_mapped(text.ptr, (int64_t)text.len);
    tt_free(text.ptr);
    tt_es low = tt_eml_decode(x, made.ptr, made.len);
    tt_drop_str(&made);
    return low;
}

static bool tt_eml_lengths(tt_eml *x, tt_es dom, tt_es wire) {
    bool same = wire.n == dom.n;
    for (int64_t i = 0; same && i < dom.n; i++) same = wire.p[i] == dom.p[i];
    int64_t over = wire.n - 253;
    if (over > 0 && same) return tt_eml_too_long(x, "The email address is too long after the @-sign ", wire.n, 253);
    if (over > 0) {
        tt_eml_putf(&x->why, "The email address is too long after the @-sign (%lld byte%s too many after IDNA encoding).", (long long)over, over == 1 ? "" : "s");
        return false;
    }
    int64_t from = 0;
    for (int64_t i = 0; i <= wire.n; i++) {
        if (!tt_eml_label_end(wire, i)) continue;
        if (i - from > 63) return tt_eml_too_long(x, "After the @-sign, periods cannot be separated by so many characters ", i - from, 63);
        from = i + 1;
    }
    return true;
}

static bool tt_eml_top(tt_eml *x, tt_es ascii) {
    bool dotted = false;
    for (int64_t i = 0; i < ascii.n; i++) dotted = dotted || ascii.p[i] == '.';
    if (!dotted) return tt_eml_fail(x, "The part after the @-sign is not valid. It should have a period.");
    uint32_t last = ascii.p[ascii.n - 1];
    if (!((last >= 'a' && last <= 'z') || (last >= 'A' && last <= 'Z')))
        return tt_eml_fail(x, "The part after the @-sign is not valid. It is not within a valid top-level domain.");
    if (tt_eml_special(ascii)) return tt_eml_fail(x, "The part after the @-sign is a special-use or reserved name that cannot be used with email.");
    return true;
}

static bool tt_eml_domain(tt_eml *x, tt_es dom, tt_es *ascii, tt_es *unicode) {
    if (dom.n > 253) return tt_eml_too_long(x, "The email address is too long after the @-sign ", dom.n, 253);
    if (!tt_eml_scan(x, dom, tt_eml_host_char, "") || !tt_eml_unsafe(x, dom, false)) return false;
    if (!tt_eml_scan(x, dom, tt_eml_uts46_valid, "")) return false;
    tt_es low = tt_eml_mapped(x, dom);
    if (!tt_eml_scan(x, low, tt_eml_host_char, " after Unicode normalization")) return false;
    const char *start = "An email address cannot have a {} immediately after the @-sign.";
    const char *end = "An email address cannot end with a {}.";
    if (!tt_eml_dotted(x, low, start, end, true) || !tt_eml_dashes(x, low)) return false;
    *ascii = low;
    if (!tt_eml_hostname(low) && !tt_eml_alabels(x, low, ascii)) return false;
    if (!tt_eml_hostname(*ascii)) return tt_eml_fail(x, "The email address contains invalid characters after the @-sign after IDNA encoding.");
    if (!tt_eml_lengths(x, dom, *ascii) || !tt_eml_top(x, *ascii)) return false;
    *unicode = *ascii;
    if (!tt_eml_contains_xn(*ascii)) return true;
    if (!tt_eml_decode_labels(x, *ascii, unicode)) return false;
    return tt_eml_scan(x, *unicode, tt_eml_host_char, "") && tt_eml_unsafe(x, *unicode, false);
}
