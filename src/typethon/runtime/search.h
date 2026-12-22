static int64_t tt_max_suffix(const unsigned char *x, int64_t m, bool flip, int64_t *period) {
    int64_t ms = -1, j = 0, k = 1, p = 1;
    while (j + k < m) {
        unsigned char a = x[j + k], b = x[ms + k];
        if (a == b) {
            if (k == p) { j += p; k = 1; }
            else k++;
        } else if ((a < b) != flip) { j += k; k = 1; p = j - ms; }
        else { ms = j; j = ms + 1; k = p = 1; }
    }
    *period = p;
    return ms;
}

typedef struct {
    const unsigned char *x;
    int64_t m, ell, per;
    bool periodic;
} tt_needle;

static tt_needle tt_needle_of(tt_str *sub) {
    tt_needle nd = {(const unsigned char *)sub->ptr, sub->len, -1, 1, true};
    if (nd.m == 0) return nd;
    int64_t p, q, i = tt_max_suffix(nd.x, nd.m, false, &p), j = tt_max_suffix(nd.x, nd.m, true, &q);
    nd.ell = i > j ? i : j;
    nd.per = i > j ? p : q;
    nd.periodic = memcmp(nd.x, nd.x + nd.per, (size_t)(nd.ell + 1)) == 0;
    if (!nd.periodic) nd.per = (nd.ell + 1 > nd.m - nd.ell - 1 ? nd.ell + 1 : nd.m - nd.ell - 1) + 1;
    return nd;
}

static int64_t tt_needle_find(tt_needle *nd, tt_str *s, int64_t from) {
    const unsigned char *x = nd->x, *y = (const unsigned char *)s->ptr;
    int64_t m = nd->m, n = s->len, ell = nd->ell, memory = -1;
    if (m == 0) return from <= n ? from : -1;
    for (int64_t at = from; at <= n - m;) {
        if (memory < 0) {
            const unsigned char *hit = memchr(y + at + ell + 1, x[ell + 1], (size_t)(n - m - at + 1));
            if (!hit) return -1;
            at = hit - y - ell - 1;
        }
        int64_t k = (ell > memory ? ell : memory) + 1;
        while (k < m && x[k] == y[at + k]) k++;
        if (k < m) {
            at += k - ell;
            memory = -1;
            continue;
        }
        k = ell;
        while (k > memory && x[k] == y[at + k]) k--;
        if (k <= memory) return at;
        at += nd->per;
        memory = nd->periodic ? m - nd->per - 1 : -1;
    }
    return -1;
}

static int64_t tt_str_find_from(tt_str *s, tt_str *sub, int64_t from) {
    if (sub->len == 1) {
        const char *hit = from < s->len ? memchr(s->ptr + from, sub->ptr[0], (size_t)(s->len - from)) : NULL;
        return hit ? hit - s->ptr : -1;
    }
    tt_needle nd = tt_needle_of(sub);
    return tt_needle_find(&nd, s, from);
}

static tt_str tt_reversed_bytes(tt_str *s) {
    tt_str r = {tt_alloc((size_t)tt_size(s->len, 1, 1)), s->len, s->len};
    for (int64_t i = 0; i < s->len; i++) r.ptr[i] = s->ptr[s->len - 1 - i];
    return r;
}

static int64_t tt_str_rfind(tt_str *s, tt_str *sub) {
    tt_str rs = tt_reversed_bytes(s), rp = tt_reversed_bytes(sub);
    tt_needle nd = tt_needle_of(&rp);
    int64_t k = tt_needle_find(&nd, &rs, 0);
    tt_free(rs.ptr);
    tt_free(rp.ptr);
    return k < 0 ? -1 : s->len - k - sub->len;
}

static bool tt_str_window(tt_str *s, int64_t start, int64_t end, tt_str *view, int64_t *first) {
    int64_t n = tt_str_len(s);
    if (end > n) end = n;
    else if (end < 0) end = end + n < 0 ? 0 : end + n;
    if (start < 0) start = start + n < 0 ? 0 : start + n;
    if (end < start) return false;
    int64_t a = tt_str_offset(s, n, start), b = tt_str_offset(s, n, end);
    *view = (tt_str){s->ptr + a, b - a, end - start};
    *first = start;
    return true;
}

static bool tt_str_affixed(tt_str *s, tt_str *affixes, int64_t n, int64_t start, int64_t end, bool tail) {
    tt_str w;
    int64_t first;
    if (!tt_str_window(s, start, end, &w, &first)) return false;
    for (int64_t k = 0; k < n; k++) {
        tt_str *p = &affixes[k];
        if (p->len <= w.len && memcmp(w.ptr + (tail ? w.len - p->len : 0), p->ptr, (size_t)p->len) == 0) return true;
    }
    return false;
}

static tt_str tt_str_removeprefix(tt_str *s, tt_str *p) {
    if (!tt_str_affixed(s, p, 1, 0, INT64_MAX, false)) return tt_copy_str(s);
    return tt_str_known(s->ptr + p->len, s->len - p->len, s->chars - p->chars);
}

static tt_str tt_str_removesuffix(tt_str *s, tt_str *p) {
    if (!tt_str_affixed(s, p, 1, 0, INT64_MAX, true)) return tt_copy_str(s);
    return tt_str_known(s->ptr, s->len - p->len, s->chars - p->chars);
}

static int64_t tt_str_locate(tt_str *s, tt_str *sub, int64_t start, int64_t end, bool last) {
    tt_str w;
    int64_t first;
    if (!tt_str_window(s, start, end, &w, &first)) return -1;
    int64_t k = last ? tt_str_rfind(&w, sub) : tt_str_find_from(&w, sub, 0);
    return k < 0 ? -1 : first + (w.chars == w.len ? k : tt_count_chars(w.ptr, k));
}

static int64_t tt_str_found(int64_t k, int line) {
    if (k < 0) tt_raise(TT_VALUE_ERROR, "substring not found", line);
    return k;
}

static int64_t tt_str_count(tt_str *s, tt_str *sub) {
    if (sub->len == 0) return tt_str_len(s) + 1;
    tt_needle nd = tt_needle_of(sub);
    int64_t n = 0, k = 0;
    while ((k = tt_needle_find(&nd, s, k)) >= 0) {
        n++;
        k += sub->len;
    }
    return n;
}

static int64_t tt_str_count_in(tt_str *s, tt_str *sub, int64_t start, int64_t end) {
    tt_str w;
    int64_t first;
    return tt_str_window(s, start, end, &w, &first) ? tt_str_count(&w, sub) : 0;
}

static tt_str tt_str_replace(tt_str *s, tt_str *old, tt_str *repl) {
    int64_t n = tt_str_count(s, old);
    tt_str r = tt_str_alloc(tt_size(s->len, n, repl->len - old->len), s->chars + n * (repl->chars - old->chars));
    tt_needle nd = tt_needle_of(old);
    int64_t at = 0, from = 0, search = 0, k;
    while ((k = tt_needle_find(&nd, s, search)) >= 0) {
        at = tt_put(r.ptr, at, s->ptr + from, k - from);
        at = tt_put(r.ptr, at, repl->ptr, repl->len);
        from = k + old->len;
        if (old->len) search = from;
        else if (k == s->len) break;
        else search = k + tt_utf8_width((unsigned char)s->ptr[k]);
    }
    tt_put(r.ptr, at, s->ptr + from, s->len - from);
    return r;
}
