#ifndef TT_RE_SCAN_MADE_H
#define TT_RE_SCAN_MADE_H

static tt_L_int tt_rx_run_made(
    tt_bytes *made, tt_str *s, int64_t pos, int64_t endpos, int64_t mode, int64_t limit, int line
) {
    int32_t *words = tt_rx_made_words(made), *code = words + TT_RX_MADE;
    tt_rx_prog p = {.code = code, .linear = words[2] ? code + words[1] : NULL, .more = TT_RX_MORE};
    return tt_rx_scan_with(&p, s, pos, endpos, mode, limit, line);
}

#endif
