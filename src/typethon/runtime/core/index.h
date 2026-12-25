static int64_t *tt_new_slots(int64_t n) {
    int64_t *s = tt_try_realloc(NULL, (size_t)tt_size(0, n, sizeof(int64_t)));
    if (!s) tt_no_memory(0);
    for (int64_t i = 0; s && i < n; i++) s[i] = -1;
    return s;
}

static int64_t tt_char_width(tt_str *s, int64_t b) {
    int64_t w = tt_utf8_width((unsigned char)s->ptr[b]);
    return w < s->len - b ? w : s->len - b;
}

static uint32_t tt_utf8_decode(const char *p, int64_t w) {
    const unsigned char *u = (const unsigned char *)p;
    if (w == 1) return u[0];
    uint32_t c = u[0] & (0xFF >> (w + 1));
    for (int64_t k = 1; k < w; k++) c = (c << 6) | (u[k] & 0x3F);
    return c;
}

#ifdef TT_COUNT_ALLOCS
static void tt_check_offset(tt_str *s, int64_t index, int64_t b) {
    int64_t k = 0;
    for (int64_t i = 0; i < index; i++) k += tt_utf8_width((unsigned char)s->ptr[k]);
    if (k != b) tt_panic("internal error: a string index lost its place", 0);
}
#else
static void tt_check_offset(tt_str *s, int64_t index, int64_t b) { (void)s, (void)index, (void)b; }
#endif

static int64_t tt_str_offset(tt_str *s, int64_t count, int64_t index) {
    if (count == s->len || index == 0) return index;
    if (index == count) return s->len;
    int64_t from = 0, b = 0;
    if (count - index < index) {
        from = count;
        b = s->len;
    }
    bool near = tt_cursor.ptr == s->ptr && tt_cursor.len == s->len;
    if (near && llabs(tt_cursor.index - index) < llabs(from - index)) {
        from = tt_cursor.index;
        b = tt_cursor.byte;
    }
    for (; from < index; from++) b += tt_utf8_width((unsigned char)s->ptr[b]);
    for (; from > index; from--) b = tt_char_before(s, b, 0);
    tt_cursor.ptr = s->ptr;
    tt_cursor.len = s->len;
    tt_cursor.index = index;
    tt_cursor.byte = b;
    tt_check_offset(s, index, b);
    return b;
}

static const char TT_LIST_STORE[] = "list assignment index out of range";
static const char TT_POP_EMPTY[] = "pop from empty list";
static const char TT_POP_RANGE[] = "pop index out of range";

static bool tt_check_index(int64_t *i, int64_t n, const char *what, int line) {
    if (*i < 0) *i += n;
    if ((uint64_t)*i < (uint64_t)n) return true;
    tt_raise(TT_INDEX_ERROR, what, line);
    return false;
}

static int64_t tt_index_from(int64_t i, int64_t n) { return i < 0 ? i + n : i; }

static bool tt_fits_index(int64_t i, int64_t n) { return (uint64_t)i < (uint64_t)n; }

static int64_t tt_clamp_index(int64_t i, int64_t n) {
    if (i < 0) {
        i += n;
        if (i < 0) i = 0;
    }
    return i > n ? n : i;
}

static tt_str tt_str_index(tt_str *s, int64_t i, int line) {
    int64_t n = tt_str_len(s);
    if (!tt_check_index(&i, n, "string index out of range", line)) return tt_no_str();
    if (n == s->len) return tt_literal(s->ptr[i], 1, 1);
    int64_t b = tt_str_offset(s, n, i);
    return tt_str_known(s->ptr + b, tt_char_width(s, b), 1);
}

static tt_str tt_str_slice(tt_str *s, int64_t a, int64_t b) {
    int64_t n = tt_str_len(s);
    a = tt_clamp_index(a, n);
    b = tt_clamp_index(b, n);
    if (b <= a) return tt_str_known("", 0, 0);
    int64_t from = tt_str_offset(s, n, a);
    int64_t to = tt_str_offset(s, n, b);
    return tt_str_known(s->ptr + from, to - from, b - a);
}

static int64_t tt_slice_bound(int64_t i, int64_t n, bool back) {
    if (i < 0) {
        i += n;
        return i < 0 ? -back : i;
    }
    return i >= n ? n - back : i;
}

static void tt_slice_size(int64_t got, int64_t want, int line) {
    char msg[112];
    snprintf(msg, sizeof msg, "attempt to assign sequence of size %lld to extended slice of size %lld", (long long)got, (long long)want);
    tt_raise(TT_VALUE_ERROR, msg, line);
}

static int64_t tt_slice_count(int64_t *start, int64_t *step, int64_t stop, int64_t given, int64_t n, int line) {
    if (*step == 0) {
        tt_raise(TT_VALUE_ERROR, "slice step cannot be zero", line);
        return 0;
    }
    if (*step < -INT64_MAX) *step = -INT64_MAX;
    bool back = *step < 0;
    if (!(given & 1)) *start = back ? INT64_MAX : 0;
    if (!(given & 2)) stop = back ? INT64_MIN : INT64_MAX;
    *start = tt_slice_bound(*start, n, back);
    stop = tt_slice_bound(stop, n, back);
    if (back) return stop < *start ? (*start - stop - 1) / -*step + 1 : 0;
    return *start < stop ? (stop - *start - 1) / *step + 1 : 0;
}

static int64_t tt_str_stride(tt_str *s, int64_t o, int64_t step, int64_t k, char *out) {
    int64_t bytes = 0, skip = step > 0 ? step : -step;
    for (int64_t taken = 0; taken < k; taken++) {
        int64_t w = tt_char_width(s, o);
        if (out) memcpy(out + bytes, s->ptr + o, (size_t)w);
        bytes += w;
        for (int64_t q = 0; taken + 1 < k && q < skip; q++) {
            if (step > 0) o += tt_utf8_width((unsigned char)s->ptr[o]);
            else do o--; while (o > 0 && tt_is_continuation((unsigned char)s->ptr[o]));
        }
    }
    return bytes;
}

static tt_str tt_str_step(tt_str *s, int64_t a, int64_t b, int64_t step, int64_t given, int line) {
    int64_t n = tt_str_len(s), k = tt_slice_count(&a, &step, b, given, n, line);
    if (k == 0) return tt_str_known("", 0, 0);
    int64_t o = tt_str_offset(s, n, a);
    tt_str r = tt_str_alloc(tt_str_stride(s, o, step, k, NULL), k);
    tt_str_stride(s, o, step, k, r.ptr);
    return r;
}

static tt_str tt_str_next(tt_str *s, int64_t *i) {
    int64_t w = tt_char_width(s, *i);
    tt_str r = tt_str_known(s->ptr + *i, w, 1);
    *i += w;
    return r;
}

static tt_str tt_str_last(tt_str *s, int64_t *k) {
    int64_t j = s->len - *k - 1;
    while ((s->ptr[j] & 0xC0) == 0x80) j--;
    int64_t w = tt_char_width(s, j);
    *k += w;
    return tt_str_known(s->ptr + j, w, 1);
}

static uint32_t tt_char_at(tt_str *s, int64_t b, int64_t *w) {
    *w = tt_char_width(s, b);
    return tt_utf8_decode(s->ptr + b, *w);
}

static int64_t tt_skip(tt_str *s, int64_t b, bool space) {
    int64_t w;
    while (b < s->len && tt_is_space(tt_char_at(s, b, &w)) == space) b += w;
    return b;
}

static int64_t tt_skip_back(tt_str *s, int64_t e, bool space) {
    while (e > 0) {
        int64_t b = e - 1, w;
        while (b > 0 && ((unsigned char)s->ptr[b] & 0xC0) == 0x80) b--;
        if (tt_is_space(tt_char_at(s, b, &w)) != space) break;
        e = b;
    }
    return e;
}

static bool tt_line_break(uint32_t c) {
    return (c >= 0x0A && c <= 0x0D) || (c >= 0x1C && c <= 0x1E) || c == 0x85 || c == 0x2028 || c == 0x2029;
}

static bool tt_str_split_next(tt_str *s, int64_t *i, tt_str *out) {
    int64_t b = tt_skip(s, *i, true);
    int64_t e = tt_skip(s, b, false);
    *i = e;
    if (b == e) return false;
    *out = tt_str_new(s->ptr + b, e - b);
    return true;
}

#define TT_LEN(table) ((int64_t)(sizeof(table) / sizeof((table)[0])))

static int64_t tt_lower_bound(const uint32_t *keys, int64_t n, int64_t stride, uint32_t c) {
    int64_t lo = 0, hi = n;
    while (lo < hi) {
        int64_t mid = (lo + hi) / 2;
        if (keys[stride * mid] < c) lo = mid + 1;
        else hi = mid;
    }
    return lo;
}

static bool tt_in_ranges(uint32_t c, const uint32_t *r, int64_t n) {
    int64_t lo = tt_lower_bound(r + 1, n, 2, c);
    return lo < n && r[2 * lo] <= c;
}

static bool tt_counted(int64_t given, int64_t wanted, bool sized, int line) {
    if (given == wanted) return true;
    char msg[96];
    const char *few = given < wanted ? "not enough" : "too many";
    if (given < wanted || (sized && TT_PYTHON >= 314))
        snprintf(msg, sizeof msg, "%s values to unpack (expected %lld, got %lld)", few, (long long)wanted,
                 (long long)given);
    else
        snprintf(msg, sizeof msg, "%s values to unpack (expected %lld)", few, (long long)wanted);
    tt_raise(TT_VALUE_ERROR, msg, line);
    return false;
}
