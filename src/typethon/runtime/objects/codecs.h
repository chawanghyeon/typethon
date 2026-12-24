static void tt_codec_key(tt_str *name, char *key, size_t size) {
    size_t n = 1;
    bool gap = false;
    key[0] = ' ';
    for (int64_t i = 0; i < name->len && n + 4 < size; i++) {
        char c = name->ptr[i];
        if (c >= 'A' && c <= 'Z') c = (char)(c + 32);
        if (!(c >= 'a' && c <= 'z') && !(c >= '0' && c <= '9') && c != '.') {
            gap = true;
            continue;
        }
        if (gap && n > 1) key[n++] = '_';
        key[n++] = c;
        gap = false;
    }
    key[n++] = ' ';
    key[n] = 0;
}

static int64_t tt_codec_named(tt_str *name, int line) {
    char key[64];
    tt_codec_key(name, key, sizeof key);
    if (name->len < 60) {
        for (int64_t codec = TT_UTF8_CODEC; codec <= TT_CP1252_CODEC; codec++) {
            if (strstr(tt_codec_names[codec], key)) return codec;
        }
        if (strstr(tt_codec_names[TT_CP1252_CODEC + 1], key)) {
            const char *why = "typethon has utf-8, utf-16, ascii, latin-1 and cp1252, not ";
            tt_raise_named(TT_NOT_IMPLEMENTED_ERROR, why, name, line);
            return -1;
        }
    }
    tt_raise_named(TT_LOOKUP_ERROR, "unknown encoding: ", name, line);
    return -1;
}

static tt_str tt_bytes_decode_named(tt_bytes *s, tt_str *name, int64_t errors, int line) {
    int64_t codec = s->len ? tt_codec_named(name, line) : TT_UTF8_CODEC;
    return codec < 0 ? tt_no_str() : tt_coded_decode(s, codec, errors, line);
}

static tt_bytes tt_str_encode_named(tt_str *s, tt_str *name, int64_t errors, int line) {
    int64_t picked = tt_codec_named(name, line);
    return picked < 0 ? tt_no_str() : tt_coded_encode(s, picked, errors, line);
}

static tt_file tt_file_open_encoded(tt_str *path, tt_str *name, int64_t mode, int64_t errors, int line) {
    tt_file f = tt_file_open(path, (char)mode, line);
    if (!f.fp) return f;
    int64_t codec = tt_codec_named(name, line);
    if (codec < 0) {
        fclose(f.fp);
        return (tt_file){0};
    }
    return tt_file_coded(f, codec, errors);
}
