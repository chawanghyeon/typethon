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

enum { TT_LANES = 16, TT_FEW = 16 };

typedef uint8_t tt_lanes __attribute__((vector_size(TT_LANES)));

static int64_t tt_lanes_hit(const uint64_t found[2], const unsigned char *at, const unsigned char *x, int64_t m) {
    for (int half = 0; half < 2; half++)
        for (uint64_t left = found[half]; left;) {
            int64_t k = 8 * half + __builtin_ctzll(left) / 8;
            if (memcmp(at + k, x, (size_t)m) == 0) return k;
            left &= ~(UINT64_C(0xff) << (8 * (k % 8)));
        }
    return -1;
}

static int64_t tt_few_find(const unsigned char *x, int64_t m, const unsigned char *y, int64_t n, int64_t from) {
    int64_t at = from;
    for (; at + TT_LANES + m - 1 <= n; at += TT_LANES) {
        tt_lanes head, tail;
        uint64_t found[2];
        memcpy(&head, y + at, TT_LANES);
        memcpy(&tail, y + at + m - 1, TT_LANES);
        head = (tt_lanes)(head == x[0]) & (tt_lanes)(tail == x[m - 1]);
        memcpy(found, &head, TT_LANES);
        int64_t k = found[0] | found[1] ? tt_lanes_hit(found, y + at, x, m) : -1;
        if (k >= 0) return at + k;
    }
    for (; at <= n - m; at++)
        if (y[at] == x[0] && memcmp(y + at, x, (size_t)m) == 0) return at;
    return -1;
}

static tt_needle tt_needle_of(tt_str *sub) {
    tt_needle nd = {(const unsigned char *)sub->ptr, sub->len, -1, 1, true};
    if (nd.m <= TT_FEW) return nd;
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
    if (m <= TT_FEW) return tt_few_find(x, m, y, n, from);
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
    if (sub->len == 1 && s->len - from < TT_FEW) {
        while (from < s->len && s->ptr[from] != sub->ptr[0]) from++;
        return from < s->len ? from : -1;
    }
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
    int64_t n = s->chars;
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
    if (sub->len == 0) return s->chars + 1;
    if (sub->len == 1) {
        int64_t found = 0;
        for (int64_t i = 0; i < s->len; i++) found += s->ptr[i] == sub->ptr[0];
        return found;
    }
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

static tt_str tt_str_replace_first(tt_str *s, tt_str *old, tt_str *repl, int64_t most, int line) {
    int64_t n = tt_str_count(s, old);
    if (most >= 0 && most < n) n = most;
    if (!tt_size_fits(s->len, n, repl->len - old->len, line)) return tt_no_str();
    int64_t size = tt_size(s->len, n, repl->len - old->len);
    tt_str r = tt_str_try(size, s->chars + n * (repl->chars - old->chars), line);
    if (!r.len) return r;
    tt_needle nd = tt_needle_of(old);
    int64_t at = 0, from = 0, search = 0;
    for (; n > 0; n--) {
        int64_t k = tt_needle_find(&nd, s, search);
        TT_KNOWN(k >= from && k <= s->len);
        at = tt_put(r.ptr, at, s->ptr + from, k - from);
        at = tt_put(r.ptr, at, repl->ptr, repl->len);
        from = search = k + old->len;
        if (!old->len) search += k == s->len || s->len == s->chars ? 1 : tt_utf8_width((unsigned char)s->ptr[k]);
    }
    tt_put(r.ptr, at, s->ptr + from, s->len - from);
    return r;
}

static tt_str tt_str_replace(tt_str *s, tt_str *old, tt_str *repl, int line) {
    return tt_str_replace_first(s, old, repl, -1, line);
}
