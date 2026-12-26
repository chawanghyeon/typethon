#ifndef TT_RE_MODULE_H
#define TT_RE_MODULE_H

static int64_t tt_rx_info(int64_t id, int64_t what, int line) {
    (void)line;
    return what == 0 ? tt_rx_progs[id].groups : tt_rx_progs[id].flags;
}

static tt_str tt_rx_text(int64_t id, int64_t what, int64_t k, int line) {
    (void)line;
    const tt_rx_prog *p = tt_rx_progs + id;
    if (what == 0) return tt_str_new(p->pattern, p->pattern_len);
    return tt_str_new(p->names[k], (int64_t)strlen(p->names[k]));
}

static tt_bytes tt_rx_bytes(int64_t id, int line) {
    (void)line;
    return tt_bytes_new(tt_rx_progs[id].pattern, tt_rx_progs[id].pattern_len);
}

static int64_t tt_rx_group(int64_t id, tt_str *name, int line) {
    (void)line;
    const tt_rx_prog *p = tt_rx_progs + id;
    if (name->len == 0) return -1;
    for (int64_t k = 1; k <= p->groups; k++)
        if ((int64_t)strlen(p->names[k]) == name->len && memcmp(p->names[k], name->ptr, (size_t)name->len) == 0) return k;
    return -1;
}

#endif
