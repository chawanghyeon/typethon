//// sort
static TT_INLINE bool tt_before_$m(tt_order_of o, const $item *a, const $item *b) {
    $ct *k = o.list;
    (void)k;
    $before
}
static void tt_place_each_$m(tt_order_of o, $item *x, int64_t n) {
    for (int64_t i = 1; i < n; i++) {
        $item v = x[i];
        int64_t j = i;
        for (; j > 0 && tt_before_$m(o, &v, &x[j - 1]); j--) x[j] = x[j - 1];
        x[j] = v;
    }
}
static void tt_halves_$m(tt_order_of o, const $item *from, $item *to, int64_t half) {
    const $item *left = from, *right = from + half, *left_end = right - 1, *right_end = right + half - 1;
    $item *end = to + 2 * half - 1;
    for (int64_t i = 0; i < half; i++) {
        bool later = tt_before_$m(o, right, left), earlier = tt_before_$m(o, right_end, left_end);
        const $item *least = later ? right : left, *most = earlier ? left_end : right_end;
        *to++ = *least;
        *end-- = *most;
        right += later;
        left += !later;
        left_end -= earlier;
        right_end -= !earlier;
    }
}
static void tt_merge_$m(tt_order_of o, const $item *from, $item *to, int64_t mid, int64_t n) {
    for (int64_t i = 0, j = mid, at = 0; at < n; at++) {
        bool later = i == mid || (j < n && tt_before_$m(o, &from[j], &from[i]));
        to[at] = later ? from[j++] : from[i++];
    }
}
static void tt_join_$m(tt_order_of o, const $item *from, $item *to, int64_t half, int64_t n) {
    if (n <= half || !tt_before_$m(o, &from[half], &from[half - 1])) memcpy(to, from, sizeof($item) * (size_t)n);
    else if ($even && n == 2 * half) tt_halves_$m(o, from, to, half);
    else tt_merge_$m(o, from, to, half, n);
}
static void tt_order_$m(tt_order_of o, $item *x, int64_t n) {
    int64_t sorted = 1;
    while (sorted < n && !tt_before_$m(o, &x[sorted], &x[sorted - 1])) sorted++;
    if (sorted >= n) return;
    for (int64_t lo = 0; lo < n; lo += TT_SORT_BLOCK) tt_place_each_$m(o, x + lo, tt_min_int(TT_SORT_BLOCK, n - lo));
    if (n <= TT_SORT_BLOCK) return;
    $item *room = tt_alloc((size_t)tt_size(0, n, sizeof($item))), *from = x, *to = room;
    for (int64_t half = TT_SORT_BLOCK; half < n; half *= 2) {
        for (int64_t lo = 0; lo < n; lo += 2 * half) tt_join_$m(o, from + lo, to + lo, half, tt_min_int(2 * half, n - lo));
        $item *made = to;
        to = from;
        from = made;
    }
    if (from != x) memcpy(x, from, sizeof($item) * (size_t)n);
    tt_free(room);
}
//// numbers
static void tt_sort_$m($ct *k, bool desc, int line) {
    (void)line;
    if ($refused) return;
    tt_order_$plain((tt_order_of){k, 0, desc}, k->data, k->len);
}
//// ranks
static uint64_t tt_lead_$m($ct *k, int64_t at, int level) {
    (void)k, (void)at, (void)level;
    $leads
}
static void tt_levels_$m(tt_order_of o, tt_ranked *x, int64_t n) {
    for (int64_t i = 0; i < n; i++) x[i].lead = tt_lead_$m(o.list, x[i].at, o.level) ^ (o.desc ? UINT64_MAX : 0);
    if (!tt_order_by_lead(x, n)) tt_order_$m(o, x, n);
    else
        for (int64_t lo = 0, hi; lo < n; lo = hi) {
            hi = tt_lead_end(x, lo, n);
            if (hi - lo > 1) tt_order_$m(o, x + lo, hi - lo);
        }
    if (o.level + 1 >= $levels) return;
    for (int64_t lo = 0, hi = 1; lo < n; lo = hi++) {
        while (hi < n && !tt_before_$m(o, &x[lo], &x[hi])) hi++;
        if (hi - lo > 1) tt_levels_$m((tt_order_of){o.list, o.level + 1, o.desc}, x + lo, hi - lo);
    }
}
static int64_t *tt_rank_$m($ct *k, bool desc, int line) {
    (void)line;
    if ($refused) return NULL;
    int64_t *p = tt_alloc((size_t)tt_size(0, k->len, sizeof(int64_t)));
    tt_ranked *x = tt_alloc((size_t)tt_size(0, k->len, sizeof(tt_ranked)));
    for (int64_t i = 0; i < k->len; i++) x[i].at = i;
    tt_levels_$m((tt_order_of){k, 0, desc}, x, k->len);
    for (int64_t i = 0; i < k->len; i++) p[i] = x[i].at;
    tt_free(x);
    return p;
}
//// sort by rank
static void tt_sort_$m($ct *l, bool desc, int line) { tt_permute_$m(l, tt_rank_$m(l, desc, line)); }
//// sorted
static $ct tt_sorted_$m($ct *c, bool desc, int line) {
    $ct l = tt_copy_$m(c);
    tt_sort_$m(&l, desc, line);
    return l;
}
