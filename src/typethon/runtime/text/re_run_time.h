#ifndef TT_RE_RUN_TIME_H
#define TT_RE_RUN_TIME_H

enum { TT_RX_MADE = 5 };

static int32_t *tt_rx_made_words(const tt_bytes *made) { return (int32_t *)(void *)made->ptr; }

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
