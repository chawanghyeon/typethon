//// list
static $ct tt_new_$m(int64_t cap) {
    $ct l;
    l.len = 0;
    l.cap = cap;
    l.data = cap ? tt_alloc((size_t)tt_size(0, cap, sizeof($e))) : NULL;
    return l;
}
static $ct tt_listed_$m(const $e *items, int64_t n) {
    $ct l = tt_new_$m(n);
    memcpy(l.data, items, sizeof(*items) * (size_t)n);
    l.len = n;
    return l;
}
static $e *tt_block_$m($ct *l) { return l->cap < 0 ? l->data - tt_front(l->cap) : l->data; }
static void tt_settle_$m($ct *l) {
    $e *block = tt_block_$m(l);
    if (l->len) memmove(block, l->data, sizeof($e) * (size_t)l->len);
    l->cap = tt_front(l->cap) + tt_room(l->cap);
    l->data = block;
}
static bool tt_resize_$m($ct *l, int64_t cap) {
    $e *data = tt_try_realloc(l->data, (size_t)tt_size(0, cap, sizeof($e)));
    if (!data) return tt_no_memory(0);
    l->data = data;
    l->cap = cap;
    return true;
}
static bool tt_reserve_$m($ct *l, int64_t len) {
    if (l->cap < 0) {
        if (len <= tt_room(l->cap)) return true;
        bool roomy = tt_front(l->cap) > l->len;
        tt_settle_$m(l);
        if (roomy && len <= l->cap) return true;
    }
    return tt_resize_$m(l, tt_grown(l->cap, len, 4));
}
static bool tt_hold_$m($ct *l, $e v) {
    if (l->len >= l->cap && !tt_reserve_$m(l, l->len + 1)) return false;
    l->data[l->len++] = v;
    return true;
}
static bool tt_push_$m($ct *l, $e v) {
    if (tt_hold_$m(l, v)) return true;
    $drop_v
    return false;
}
static $ct tt_fit_$m($ct l) {
    if (l.cap < 0) tt_settle_$m(&l);
    if (l.len < l.cap) {
        if (l.len) {
            l.data = tt_realloc(l.data, (size_t)tt_size(0, l.len, sizeof($e)));
        } else {
            tt_free(l.data);
            l.data = NULL;
        }
        l.cap = l.len;
    }
    return l;
}
static $e tt_pop_$m($ct *l, int line) {
    if (l->len == 0) {
        tt_raise(TT_INDEX_ERROR, TT_POP_EMPTY, line);
        return ($e){0};
    }
    return l->data[--l->len];
}
static $e tt_lift_$m($ct *l, int64_t i) {
    $e v = l->data[i];
    memmove(&l->data[i], &l->data[i + 1], sizeof($e) * (size_t)(l->len - i - 1));
    l->len--;
    return v;
}
static $e tt_pop_at_$m($ct *l, int64_t i, const char *msg, int line) {
    if (!tt_check_index(&i, l->len, msg, line)) return ($e){0};
    if (i > 0 || !tt_can_shift(l->cap, l->len)) return tt_lift_$m(l, i);
    l->cap = tt_shifted(l->cap, 1);
    l->len--;
    return *l->data++;
}
static bool tt_open_front_$m($ct *l) {
    if (l->cap < 0 && tt_front(l->cap) > 0) return true;
    int64_t front = l->len + 4, room = l->len + 4;
    if (l->len < 8 || room > TT_SHIFT_MAX / 2) return false;
    $e *block = tt_try_realloc(NULL, (size_t)tt_size(0, front + room, sizeof($e)));
    if (!block) return false;
    memcpy(block + front, l->data, sizeof($e) * (size_t)l->len);
    tt_free(tt_block_$m(l));
    l->data = block + front;
    l->cap = tt_fronted(front, room);
    return true;
}
static void tt_insert_$m($ct *l, int64_t i, $e v) {
    i = tt_clamp_index(i, l->len);
    if (i == 0 && tt_open_front_$m(l)) {
        l->cap = tt_shifted(l->cap, -1);
        l->data--;
        l->len++;
        l->data[0] = v;
        return;
    }
    if (!tt_push_$m(l, v)) return;
    memmove(&l->data[i + 1], &l->data[i], sizeof($e) * (size_t)(l->len - 1 - i));
    l->data[i] = v;
}
static void tt_swap_$m($ct *l, int64_t i, int64_t j) {
    $e t = l->data[i];
    l->data[i] = l->data[j];
    l->data[j] = t;
}
static $e *tt_at_$m($ct *l, int64_t i) { return &l->data[i]; }
static void tt_permute_$m($ct *l, int64_t *p) {
    if (!p) return;
    $e *t = tt_alloc((size_t)tt_size(0, l->len + 1, sizeof($e)));
    for (int64_t i = 0; i < l->len; i++) t[i] = l->data[p[i]];
    if (l->len) memcpy(l->data, t, sizeof($e) * (size_t)l->len);
    tt_free(t);
    tt_free(p);
}
static $ct tt_permuted_$m($ct l, int64_t *p) {
    tt_permute_$m(&l, p);
    return l;
}
static $e tt_take_$m($ct l, int64_t i, int line) {
    $e v = i < 0 ? ($e){0} : tt_lift_$m(&l, i);
    tt_drop_$m(&l);
    return v;
}
static void tt_drop_$m($ct *l) {
    $drop_items
    tt_free(tt_block_$m(l));
}
static void tt_clear_$m($ct *l) {
    $drop_items
    l->len = 0;
}
static $ct tt_copy_$m($ct *l) {
    $ct r = tt_new_$m(l->len);
    $copy_items
    r.len = l->len;
    return r;
}
static $ct tt_slice_$m($ct *l, int64_t a, int64_t b) {
    a = tt_clamp_index(a, l->len);
    b = tt_clamp_index(b, l->len);
    $ct r = {0};
    if (b <= a || !tt_resize_$m(&r, b - a)) return r;
    for (int64_t i = a; i < b; i++) tt_push_$m(&r, $item_copy);
    return r;
}
static $ct tt_view_$m($ct *l, int64_t a, int64_t b) {
    a = tt_clamp_index(a, l->len);
    b = tt_clamp_index(b, l->len);
    int64_t n = b > a ? b - a : 0;
    $ct r = tt_new_$m(n);
    if (n) memcpy(r.data, &l->data[a], sizeof($e) * (size_t)n);
    r.len = n;
    return r;
}
static $ct tt_view_take_$m($ct l, int64_t a, int64_t b) {
    $ct r = tt_view_$m(&l, a, b);
    tt_free(tt_block_$m(&l));
    return r;
}
static $ct tt_step_$m($ct *l, int64_t a, int64_t b, int64_t step, int64_t given, int line) {
    int64_t k = tt_slice_count(&a, &step, b, given, l->len, line);
    $ct r = {0};
    if (k == 0 || !tt_resize_$m(&r, k)) return r;
    for (int64_t j = 0; j < k; j++) {
        int64_t i = a + j * step;
        tt_push_$m(&r, $item_copy);
    }
    return r;
}
static $ct tt_slice_take_$m($ct l, int64_t a, int64_t b, int64_t step, int64_t given, int line) {
    int64_t k = tt_slice_count(&a, &step, b, given, l.len, line);
    $ct r = {0};
    if (k && tt_resize_$m(&r, k)) {
        int64_t stride = step < 0 ? -step : step, last = a + (k - 1) * step, low = step < 0 ? last : a;
        for (int64_t j = 0; j < k; j++) r.data[r.len++] = l.data[a + j * step];
        for (int64_t i = l.len; i-- > 0;)
            if (i < low || i > low + (k - 1) * stride || (i - low) % stride) tt_drop_item_$m(&l, i);
        l.len = 0;
    }
    tt_drop_$m(&l);
    return r;
}
static $ct tt_slice_out_$m($ct *l, int64_t a, int64_t b, int64_t step, int64_t given, int line) {
    $ct held = step ? *l : ($ct){0};
    if (step) *l = ($ct){0};
    return tt_slice_take_$m(held, a, b, step, given, line);
}
static $ct tt_keep_$m($ct *l, const int64_t *kept, int64_t count) {
    $ct r = {0};
    if (count == 0 || !tt_resize_$m(&r, count)) return r;
    int64_t left = 0;
    for (int64_t i = 0; i < l->len; i++) {
        if (r.len < count && kept[r.len] == i) r.data[r.len++] = l->data[i];
        else l->data[left++] = l->data[i];
    }
    l->len = left;
    return r;
}
static void tt_reverse_$m($ct *l) {
    for (int64_t i = 0, j = l->len - 1; i < j; i++, j--) {
        $e t = l->data[i];
        l->data[i] = l->data[j];
        l->data[j] = t;
    }
}
static $ct tt_repeat_$m($ct *l, int64_t n, int line) {
    int64_t k = n > 0 && l->len ? n : 0;
    $ct r = {0};
    if (!tt_size_fits(0, l->len, k, line) || !tt_size_fits(0, l->len * k, sizeof($e), line)) return r;
    if (k == 0 || !tt_resize_$m(&r, l->len * k)) return r;
    for (int64_t c = 0; c < k; c++)
        for (int64_t i = 0; i < l->len; i++) tt_push_$m(&r, $item_copy);
    return r;
}
static void tt_extend_$m($ct *l, $ct *r) {
    int64_t n = r->len;
    for (int64_t i = 0; i < n; i++)
        if (!tt_push_$m(l, $copy_from)) return;
}
static void tt_absorb_$m($ct *l, $ct r) {
    for (int64_t i = 0; i < r.len; i++) tt_push_$m(l, r.data[i]);
    tt_free(tt_block_$m(&r));
}
static void tt_drop_item_$m($ct *l, int64_t p) { $drop_at }
static void tt_drop_run_$m($ct *l, int64_t a, int64_t k) {
    while (k-- > 0) tt_drop_item_$m(l, a + k);
}
static bool tt_splice_at_$m($ct *l, int64_t a, int64_t b, int64_t step, int64_t given, $ct *r, bool take, int line) {
    int64_t tail, k = tt_slice_count(&a, &step, b, given, l->len, line);
    if (step == 0) return false;
    if (step != 1 && k != r->len) {
        tt_slice_size(r->len, k, line);
        return false;
    }
    if (step != 1) {
        for (int64_t i = 0; i < k; i++) {
            tt_drop_item_$m(l, a + i * step);
            l->data[a + i * step] = take ? r->data[i] : $copy_from;
        }
        return true;
    }
    int64_t len = tt_size(l->len - k, r->len, 1);
    if (len > l->cap && !tt_reserve_$m(l, len)) return false;
    tt_drop_run_$m(l, a, k);
    tail = l->len - a - k;
    if (tail) memmove(&l->data[a + r->len], &l->data[a + k], sizeof($e) * (size_t)tail);
    for (int64_t i = 0; i < r->len; i++) l->data[a + i] = take ? r->data[i] : $copy_from;
    l->len = len;
    return true;
}
static void tt_splice_$m($ct *l, int64_t a, int64_t b, int64_t step, int64_t given, $ct *r, int line) {
    tt_splice_at_$m(l, a, b, step, given, r, false, line);
}
static void tt_splice_move_$m($ct *l, int64_t a, int64_t b, int64_t step, int64_t given, $ct r, int line) {
    if (tt_splice_at_$m(l, a, b, step, given, &r, true, line)) tt_free(tt_block_$m(&r));
    else tt_drop_$m(&r);
}
static void tt_delete_$m($ct *l, int64_t a, int64_t b, int64_t step, int64_t given, int line) {
    int64_t k = tt_slice_count(&a, &step, b, given, l->len, line), w;
    bool run = step == 1;
    if (k == 0) return;
    if (run) tt_drop_run_$m(l, a, k);
    if (step < 0) {
        a += (k - 1) * step;
        step = -step;
    }
    w = a;
    for (int64_t c = 0; c < k; c++) {
        int64_t p = a + c * step, to = c + 1 < k ? p + step : l->len;
        if (!run) tt_drop_item_$m(l, p);
        if (to > p + 1) memmove(&l->data[w], &l->data[p + 1], sizeof($e) * (size_t)(to - p - 1));
        w += to - p - 1;
    }
    l->len = w;
}
static $ct tt_concat_$m($ct *a, $ct *b) {
    $ct r = {0};
    int64_t n = a->len + b->len;
    if (n == 0 || !tt_resize_$m(&r, n)) return r;
    tt_extend_$m(&r, a);
    tt_extend_$m(&r, b);
    return r;
}

//// search
static int64_t tt_find_in_$m($ct *l, $e *v) {
    for (int64_t i = 0; i < l->len; i++)
        if ($same(&l->data[i], v)) return i;
    return -1;
}
static bool tt_in_$m($ct *l, $key) { return tt_find_in_$m(l, $item) >= 0; }
static int64_t tt_index_$m($ct *l, $key, int line) {
    int64_t i = tt_find_in_$m(l, $item);
    if (i < 0) { $not_among }
    return i;
}
static int64_t tt_index_in_$m($ct *l, $key, int64_t start, int64_t stop, int line) {
    int64_t a = tt_clamp_index(start, l->len), b = tt_clamp_index(stop, l->len);
    for (int64_t i = a; i < b; i++)
        if ($same(&l->data[i], $item)) return i;
    $not_among
    return 0;
}
static int64_t tt_count_$m($ct *l, $key) {
    int64_t n = 0;
    for (int64_t i = 0; i < l->len; i++) n += $same(&l->data[i], $item);
    return n;
}
static void tt_remove_$m($ct *l, $key, int line) {
    int64_t i = tt_find_in_$m(l, $item);
    if (i < 0) {
        tt_raise(TT_VALUE_ERROR, "list.remove(x): x not in list", line);
        return;
    }
    $e x = tt_pop_at_$m(l, i, "", line);
    $drop_x
}

//// mixed
static bool tt_in_mixed_$m($ct *l, $other v) {
    for (int64_t i = 0; i < l->len; i++)
        if ($cmp(l->data[i], v) == 0) return true;
    return false;
}

//// sum int
static int64_t tt_sum_$m($ct *l, int64_t s, int line) {
    for (int64_t i = 0; i < l->len; i++)
        if (__builtin_add_overflow(s, l->data[i], &s)) {
            tt_too_big(line);
            break;
        }
    return s;
}

//// sum float
static double tt_sum_$m($ct *l, double s, int line) {
    double c = 0.0;
    for (int64_t i = 0; i < l->len; i++) tt_fsum_add(&s, &c, l->data[i]);
    return tt_fsum_end(s, c);
}

//// sum library
static $e tt_sum_$m($ct *l, $e *s, int line) {
    $e r = tt_copy_$em(s);
    for (int64_t i = 0; i < l->len && !tt_unwinding; i++) {
        $e t = tt_add_$em(&r, &l->data[i], line);
        tt_drop_$em(&r);
        r = t;
    }
    return r;
}

//// sum value
static $e tt_sum_$m($ct *l, $e s, int line) {
    for (int64_t i = 0; i < l->len && !tt_unwinding; i++) tt_sum_step_$em(&s, l->data[i], line);
    return s;
}

//// any all
static bool tt_any_$m($ct *l) {
    for (int64_t i = 0; i < l->len; i++)
        if (l->data[i]) return true;
    return false;
}
static bool tt_all_$m($ct *l) {
    for (int64_t i = 0; i < l->len; i++)
        if (!l->data[i]) return false;
    return true;
}

//// extremes
static $e tt_max_$m($ct *l, int line) {
    if (l->len == 0) {
        tt_raise(TT_VALUE_ERROR, "max() $empty", line);
        return ($e){0};
    }
    int64_t best = 0;
    for (int64_t i = 1; i < l->len; i++)
        if ($above) best = i;
    return $best;
}
static $e tt_max_or_$m($ct *l, $e dflt) {
    if (l->len == 0) return dflt;
    $drop_default
    return tt_max_$m(l, 0);
}
static $e tt_min_$m($ct *l, int line) {
    if (l->len == 0) {
        tt_raise(TT_VALUE_ERROR, "min() $empty", line);
        return ($e){0};
    }
    int64_t best = 0;
    for (int64_t i = 1; i < l->len; i++)
        if ($below) best = i;
    return $best;
}
static $e tt_min_or_$m($ct *l, $e dflt) {
    if (l->len == 0) return dflt;
    $drop_default
    return tt_min_$m(l, 0);
}

//// random
static void tt_shuffle_$m(int64_t *st, $ct *l) {
    for (int64_t i = l->len - 1; i >= 1; i--) {
        int64_t j = tt_rng_below(st, i + 1);
        $e t = l->data[i];
        l->data[i] = l->data[j];
        l->data[j] = t;
    }
}
static $e tt_choice_$m(int64_t *st, $ct *l, int line) {
    int64_t i = tt_rng_choose(st, l->len, line);
    if (l->len == 0) return $zero;
    return $item_copy;
}
static $ct tt_sample_$m(int64_t *st, $ct *l, int64_t k, int line) {
    if (k < 0 || k > l->len) {
        tt_raise(TT_VALUE_ERROR, "Sample larger than population or is negative", line);
        return tt_new_$m(0);
    }
    $ct r = tt_new_$m(k);
    int64_t *picked = tt_alloc((size_t)tt_size(0, k, sizeof(int64_t)));
    tt_rng_sample(st, l->len, k, picked);
    for (int64_t n = 0; n < k; n++) {
        int64_t i = picked[n];
        r.data[r.len++] = $item_copy;
    }
    tt_free(picked);
    return r;
}

//// weights
static int64_t tt_draws_$m($ct *w, int64_t n, int64_t k, int line) {
    double total = 0.0;
    for (int64_t i = 0; i < w->len; i++) total += (double)w->data[i];
    if (w->len != n) tt_raise(TT_VALUE_ERROR, "The number of weights does not match the population", line);
    else if (n == 0) tt_raise(TT_INDEX_ERROR, "list index out of range", line);
    else if (total <= 0.0) tt_raise(TT_VALUE_ERROR, "Total of weights must be greater than zero", line);
    else if (!isfinite(total)) tt_raise(TT_VALUE_ERROR, "Total of weights must be finite", line);
    return k;
}
static int64_t tt_weighted_$m(int64_t *st, $ct *w) {
    double *cum = tt_alloc((size_t)tt_size(0, w->len, sizeof(double)));
    double total = 0.0;
    for (int64_t i = 0; i < w->len; i++) {
        total += (double)w->data[i];
        cum[i] = total;
    }
    double x = tt_rng_random(st) * total;
    int64_t lo = 0, hi = w->len - 1;
    while (lo < hi) {
        int64_t mid = (lo + hi) / 2;
        if (x < cum[mid]) hi = mid;
        else lo = mid + 1;
    }
    tt_free(cum);
    return lo;
}

//// repr
static void tt_repr_$m($ct *l) {
    $open
    for (int64_t i = 0; i < l->len; i++) {
        if (i) tt_out_text(", ");
        $repr_item
    }
    $close
}
