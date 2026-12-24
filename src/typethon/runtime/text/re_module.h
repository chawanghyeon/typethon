#ifndef TT_RE_MODULE_H
#define TT_RE_MODULE_H

static void tt_rx_record(const tt_rx *m, tt_L_int *out) {
    for (int64_t k = 0; k <= m->nslots; k++) tt_push_L_int(out, m->slots[k]);
}

static int64_t tt_rx_clamp(int64_t at, int64_t n) { return at < 0 ? 0 : at > n ? n : at; }

static tt_L_int tt_rx_scan_read(
    tt_rx m, const tt_rx_prog *p, int64_t pos, int64_t endpos, int64_t mode, int64_t limit, int line
) {
    tt_L_int out = tt_new_L_int(0);
    int64_t found = 0;
    int64_t end = tt_rx_clamp(endpos, m.n), from = tt_rx_clamp(pos, m.n);
    int status = 0;
    bool must = false, repeating = mode == 3;
    tt_rx_open(&m, p, end);
    while (from <= end && (repeating ? (limit == 0 || found < limit) : found == 0)) {
        status = tt_rx_search(&m, from, must, mode == 1, mode < 2);
        if (status != 1) break;
        tt_rx_record(&m, &out);
        found++;
        must = m.slots[1] == m.slots[0];
        from = m.slots[1];
        tt_rx_forget(&m, from);
    }
    tt_rx_close(&m);
    if (status < 0) {
        tt_free(out.data);
        tt_raise(TT_MEMORY_ERROR, "the regular expression needs too much memory", line);
        return tt_new_L_int(0);
    }
    return out;
}

static tt_L_int tt_rx_scan_with(
    const tt_rx_prog *p, tt_str *s, int64_t pos, int64_t endpos, int64_t mode, int64_t limit, int line
) {
    tt_rx m = {0};
    tt_rx_read(&m, s->ptr, s->len, s->chars);
    return tt_rx_scan_read(m, p, pos, endpos, mode, limit, line);
}

static tt_L_int tt_rx_scan(int64_t id, tt_str *s, int64_t pos, int64_t endpos, int64_t mode, int64_t limit, int line) {
    return tt_rx_scan_with(tt_rx_progs + id, s, pos, endpos, mode, limit, line);
}

static tt_L_int tt_rx_scan_bytes(
    int64_t id, tt_bytes *s, int64_t pos, int64_t endpos, int64_t mode, int64_t limit, int line
) {
    tt_rx m = {0};
    tt_rx_read_bytes(&m, (const unsigned char *)s->ptr, s->len);
    return tt_rx_scan_read(m, tt_rx_progs + id, pos, endpos, mode, limit, line);
}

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
