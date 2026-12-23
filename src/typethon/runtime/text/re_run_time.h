#ifndef TT_RE_RUN_TIME_H
#define TT_RE_RUN_TIME_H

enum { TT_RX_MADE = 5 };

static const int32_t *tt_rx_made_words(const tt_bytes *made) { return (const int32_t *)(const void *)made->ptr; }

static tt_L_int tt_rx_run_made(
    tt_bytes *made, tt_str *s, int64_t pos, int64_t endpos, int64_t mode, int64_t limit, int line
) {
    const int32_t *words = tt_rx_made_words(made), *code = words + TT_RX_MADE;
    tt_rx_prog p = {.code = code, .linear = words[2] ? code + words[1] : NULL, .more = TT_RX_MORE};
    return tt_rx_scan_with(&p, s, pos, endpos, mode, limit, line);
}

static int64_t tt_rx_made_info(tt_bytes *made, int64_t what, int line) {
    (void)line;
    return tt_rx_made_words(made)[what == 0 ? 4 : 3];
}

static tt_str tt_rx_made_text(tt_bytes *made, int64_t group, int line) {
    const int32_t *words = tt_rx_made_words(made), *names = words + TT_RX_MADE + words[1] + words[2];
    const char *text = (const char *)(names + 2 * ((int64_t)words[4] + 1));
    (void)line;
    if (group < 0) return tt_str_new(text, made->len - (text - made->ptr));
    return tt_str_new(text + names[2 * group], names[2 * group + 1]);
}

#endif
