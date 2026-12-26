static bool tt_decodes(char *p, int64_t n, int line) {
    tt_bytes read = {.ptr = p, .len = n};
    int64_t end = 0;
    const char *why = "";
    for (int64_t i = tt_ascii_end(p, n, 0); i < n; i = tt_ascii_end(p, n, end)) {
        if (tt_utf8_step((const unsigned char *)p, n, i, &end, &why)) continue;
        tt_decode_error(&read, TT_UTF8_CODEC, i, end, why, line);
        return false;
    }
    return true;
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
