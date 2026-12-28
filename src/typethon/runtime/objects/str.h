static tt_str tt_str_alloc(int64_t n, int64_t chars) { return (tt_str){tt_alloc((size_t)n), n, chars}; }

static int64_t tt_put(char *dst, int64_t at, const char *src, int64_t n) {
    tt_copy_bytes(dst + at, src, (size_t)n);
    return at + n;
}

static tt_str tt_literal(int64_t at, int64_t n, int64_t chars) {
    TT_KNOWN((size_t)at < sizeof tt_literals);
    return (tt_str){(char *)tt_literals + at, n, chars};
}

static bool tt_str_static(tt_str *s) { return (uintptr_t)s->ptr - (uintptr_t)tt_literals < sizeof tt_literals; }

static tt_str tt_str_known(const char *s, int64_t n, int64_t chars) {
    if (n == 0 || (n == 1 && (unsigned char)s[0] < 0x80)) return tt_literal(n ? s[0] : 0, n, n);
    tt_str r = tt_str_alloc(n, chars);
    tt_copy_bytes(r.ptr, s, (size_t)n);
    return r;
}

static tt_str tt_str_new(const char *s, int64_t n) { return tt_str_known(s, n, tt_count_chars(s, n)); }

static tt_str tt_fixed_str(const char *s) { return tt_str_new(s, (int64_t)strlen(s)); }

static tt_str tt_text_str(tt_text *text) {
    int64_t n = (int64_t)text->len, chars = tt_count_chars(text->ptr, n);
    if (n > 1) return (tt_str){tt_realloc(text->ptr, text->len), n, chars};
    tt_str r = tt_str_known(text->ptr, n, chars);
    tt_free(text->ptr);
    return r;
}

#ifdef TT_COUNT_ALLOCS
static void tt_check_count(tt_str *s) {
    if (s->chars != tt_count_chars(s->ptr, s->len)) tt_panic("internal error: a string holds a wrong length", 0);
}

static void tt_check_chars(tt_str *s) {
    tt_check_count(s);
    int64_t end = 0;
    const char *why = "";
    if (tt_utf8_broken(s->ptr, s->len, 0, &end, &why) != s->len) tt_panic("internal error: a string holds broken text", 0);
}
#else
static void tt_check_count(tt_str *s) { (void)s; }
static void tt_check_chars(tt_str *s) { (void)s; }
#endif

static inline void tt_drop_bytes(tt_str *s) {
    if (tt_str_static(s)) return;
    tt_forget_cursor(s->ptr);
    tt_free(s->ptr);
}

static void tt_drop_str(tt_str *s) {
    tt_check_chars(s);
    tt_drop_bytes(s);
}

static tt_str tt_str_try(int64_t n, int64_t chars, int line) {
    char *p = n > TT_MOST_ITEMS ? NULL : tt_try_alloc((size_t)n);
    if (p) return (tt_str){p, n, chars};
    tt_no_memory(line);
    return tt_no_str();
}

static bool tt_str_reserve(tt_str *s, int64_t cap) {
    bool fixed = tt_str_static(s);
    if (!fixed) tt_forget_cursor(s->ptr);
    char *p = tt_try_realloc(fixed ? NULL : s->ptr, (size_t)cap);
    if (!p) return tt_no_memory(0);
    if (fixed) tt_put(p, 0, s->ptr, s->len);
    s->ptr = p;
    return true;
}

static tt_str tt_copy_str(tt_str *s) { return tt_str_static(s) ? *s : tt_str_known(s->ptr, s->len, s->chars); }

static void tt_extend_str(tt_str *a, tt_str *b) {
    int64_t n = tt_size(a->len, 1, b->len);
    bool full = tt_str_static(a) || (uint64_t)n > tt_usable(a->ptr);
    if (full && !tt_str_reserve(a, tt_grown(0, n, 16))) return;
    a->len = tt_put(a->ptr, a->len, b->ptr, b->len);
    a->chars += b->chars;
}

static tt_str tt_str_build(tt_str **pieces, int64_t n) {
    int64_t len = 0, chars = 0;
    for (int64_t i = 0; i < n; i++) {
        len = tt_size(len, 1, pieces[i]->len);
        chars += pieces[i]->chars;
    }
    tt_str r = tt_str_try(len, chars, 0);
    for (int64_t i = 0, at = 0; r.len && i < n; i++) at = tt_put(r.ptr, at, pieces[i]->ptr, pieces[i]->len);
    return r;
}

static tt_str tt_concat_str(tt_str *a, tt_str *b) { return tt_str_build((tt_str *[]){a, b}, 2); }

static void tt_str_push(tt_str *acc, tt_str *piece) {
    int64_t n = tt_size(acc->len, 1, piece->len);
    bool full = acc->len == 0 || tt_str_static(acc) || tt_grown(0, acc->len, 16) < n;
    if (full && !tt_str_reserve(acc, tt_grown(0, n, 16))) return;
    acc->len = tt_put(acc->ptr, acc->len, piece->ptr, piece->len);
    acc->chars += piece->chars;
}

static int tt_bytes_order(const char *a, const char *b, int64_t n) {
    int64_t i = 0;
    for (; i + 8 <= n && i < 32; i += 8) {
        uint64_t x = tt_swar_load(a + i), y = tt_swar_load(b + i);
        if (x != y) return __builtin_bswap64(x) < __builtin_bswap64(y) ? -1 : 1;
    }
    if (n - i >= 8) return memcmp(a + i, b + i, (size_t)(n - i));
    for (; i < n; i++)
        if (a[i] != b[i]) return (unsigned char)a[i] < (unsigned char)b[i] ? -1 : 1;
    return 0;
}

static int tt_str_cmp(tt_str *a, tt_str *b) {
    int c = tt_bytes_order(a->ptr, b->ptr, a->len < b->len ? a->len : b->len);
    if (c) return c;
    return (a->len > b->len) - (a->len < b->len);
}

static int tt_utf8_width(unsigned char c) { return c < 0x80 ? 1 : c < 0xE0 ? 2 : c < 0xF0 ? 3 : 4; }

static bool tt_is_space(uint32_t c);
static int tt_decimal(uint32_t c);

static int tt_decimal(uint32_t c);

static int64_t tt_str_len(tt_str *s) {
    tt_check_count(s);
    return s->chars;
}

static bool tt_str_eq(tt_str *a, tt_str *b) {
    return a->len == b->len && (a->ptr == b->ptr || tt_bytes_order(a->ptr, b->ptr, a->len) == 0);
}
