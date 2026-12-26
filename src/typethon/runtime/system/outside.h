static bool tt_decodes(const char *p, int64_t n, int line) {
    tt_bytes read = {.ptr = (char *)p, .len = n};
    int64_t end = 0;
    const char *why = "";
    int64_t bad = tt_utf8_broken(p, n, 0, &end, &why);
    if (bad < n) tt_decode_error(&read, TT_UTF8_CODEC, bad, end, why, line);
    return bad == n;
}

static tt_str tt_outside_str(const char *p, int64_t n, int line) {
    return !tt_unwinding && tt_decodes(p, n, line) ? tt_str_new(p, n) : tt_no_str();
}

static tt_str tt_outside_cstr(const char *s, int line) { return tt_outside_str(s, (int64_t)strlen(s), line); }

static tt_str tt_outside_text(tt_text *text, int line) {
    if (!tt_unwinding && tt_decodes(text->ptr, (int64_t)text->len, line)) return tt_text_str(text);
    tt_free(text->ptr);
    return tt_no_str();
}

static tt_str tt_outside_said(const char *said) {
    int64_t n = (int64_t)strlen(said);
    char *mended = tt_alloc((size_t)tt_size(0, n, 3));
    tt_str r = tt_str_new(mended, tt_utf8_mend(mended, said, n));
    tt_free(mended);
    return r;
}

static char *tt_cstr(tt_str *s) {
    char *name = tt_alloc((size_t)tt_size(s->len, 1, 1));
    if (s->len) memcpy(name, s->ptr, (size_t)s->len);
    name[s->len] = 0;
    return name;
}

static char *tt_path_cstr(tt_str *path, int line) {
    if (memchr(path->ptr, 0, (size_t)path->len)) {
        tt_raise(TT_VALUE_ERROR, "embedded null byte", line);
        return NULL;
    }
    return tt_cstr(path);
}
