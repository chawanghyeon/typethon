static TT_THREAD void (*tt_outside_still)(bool still);

static void tt_outside_hold(bool still) {
    if (tt_outside_still) tt_outside_still(still);
}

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

static char *tt_known_cstr(tt_str *s) { return memchr(s->ptr, 0, (size_t)s->len) ? NULL : tt_cstr(s); }

#define TT_BROKEN_ARGUMENT "argument must be encoded string without null bytes, not str"

static char *tt_unbroken_cstr(tt_str *s, int error, const char *said, int line) {
    char *whole = tt_known_cstr(s);
    if (whole == NULL) tt_raise(error, said, line);
    return whole;
}

static char *tt_path_cstr(tt_str *path, int line) {
    return tt_unbroken_cstr(path, TT_VALUE_ERROR, "embedded null byte", line);
}

static char *tt_call_cstr(tt_str *path, const char *call, const char *which, int line) {
    if (TT_PYTHON < 312) return tt_path_cstr(path, line);
    char *whole = tt_known_cstr(path);
    if (whole == NULL) tt_raise_said(TT_VALUE_ERROR, line, "%s: embedded null character in %s", call, which);
    return whole;
}

static char *tt_path_of(tt_str *path, const char *call, int line) { return tt_call_cstr(path, call, "path", line); }

static char *tt_text_cstr(tt_str *text, int line) {
    return tt_unbroken_cstr(text, TT_VALUE_ERROR, "embedded null character", line);
}

static char *tt_host_cstr(tt_str *host, int line) {
    return tt_unbroken_cstr(host, TT_TYPE_ERROR, "host name must not contain null character", line);
}
