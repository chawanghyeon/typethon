//// list
static $ct tt_new_$m(int64_t cap) {
    $ct l;
    l.len = 0;
    l.cap = cap;
    l.data = cap ? tt_alloc((size_t)tt_size(0, cap, sizeof($e))) : NULL;
    return l;
}
static void tt_push_$m($ct *l, $e v) {
    if (l->len == l->cap) {
        l->cap = tt_grown(l->cap, l->len + 1, 4);
        l->data = tt_realloc(l->data, (size_t)tt_size(0, l->cap, sizeof($e)));
    }
    l->data[l->len++] = v;
}
static $ct tt_fit_$m($ct l) {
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
        tt_raise(TT_INDEX_ERROR, "pop from empty list", line);
        return ($e){0};
    }
    return l->data[--l->len];
}
static $e tt_pop_at_$m($ct *l, int64_t i, const char *msg, int line) {
    if (!tt_check_index(&i, l->len, msg, line)) return ($e){0};
    $e v = l->data[i];
    memmove(&l->data[i], &l->data[i + 1], sizeof($e) * (size_t)(l->len - i - 1));
    l->len--;
    return v;
}
static void tt_insert_$m($ct *l, int64_t i, $e v) {
    i = tt_clamp_index(i, l->len);
    tt_push_$m(l, v);
    memmove(&l->data[i + 1], &l->data[i], sizeof($e) * (size_t)(l->len - 1 - i));
    l->data[i] = v;
}
static void tt_swap_$m($ct *l, int64_t i, int64_t j, int line) {
    if (!tt_check_index(&i, l->len, TT_LIST_INDEX, line) || !tt_check_index(&j, l->len, TT_LIST_INDEX, line))
        return;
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
    $e v = i < 0 ? ($e){0} : tt_pop_at_$m(&l, i, "", line);
    tt_drop_$m(&l);
    return v;
}
static void tt_drop_$m($ct *l) {
    $drop_items
    tt_free(l->data);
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
    $ct r = tt_new_$m(b > a ? b - a : 0);
    for (int64_t i = a; i < b; i++) tt_push_$m(&r, $item_copy);
    return r;
}
static $ct tt_step_$m($ct *l, int64_t a, int64_t b, int64_t step, int64_t given, int line) {
    int64_t k = tt_slice_count(&a, &step, b, given, l->len, line);
    $ct r = tt_new_$m(k);
    for (int64_t j = 0; j < k; j++) {
        int64_t i = a + j * step;
        tt_push_$m(&r, $item_copy);
    }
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
    if (!tt_size_fits(0, l->len, k, line) || !tt_size_fits(0, l->len * k, sizeof($e), line)) return ($ct){0};
    $ct r = tt_new_$m(l->len * k);
    for (int64_t c = 0; c < k; c++)
        for (int64_t i = 0; i < l->len; i++) tt_push_$m(&r, $item_copy);
    return r;
}
static void tt_extend_$m($ct *l, $ct *r) {
    int64_t n = r->len;
    for (int64_t i = 0; i < n; i++) tt_push_$m(l, $copy_from);
}
static void tt_absorb_$m($ct *l, $ct r) {
    for (int64_t i = 0; i < r.len; i++) tt_push_$m(l, r.data[i]);
    tt_free(r.data);
}
static $ct tt_concat_$m($ct *a, $ct *b) {
    $ct r = tt_new_$m(a->len + b->len);
    tt_extend_$m(&r, a);
    tt_extend_$m(&r, b);
    return r;
}

//// search
static int64_t tt_find_in_$m($ct *l, $e *v) {
    for (int64_t i = 0; i < l->len; i++)
        if (tt_eq_$em(&l->data[i], v)) return i;
    return -1;
}
static bool tt_in_$m($ct *l, $key) { return tt_find_in_$m(l, $item) >= 0; }
static int64_t tt_index_$m($ct *l, $key, int line) {
    int64_t i = tt_find_in_$m(l, $item);
    if (i < 0) { $not_in_list }
    return i;
}
static int64_t tt_count_$m($ct *l, $key) {
    int64_t n = 0;
    for (int64_t i = 0; i < l->len; i++) n += tt_eq_$em(&l->data[i], $item);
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
        if (tt_lt_$em(&l->data[best], &l->data[i])) best = i;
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
        if (tt_lt_$em(&l->data[i], &l->data[best])) best = i;
    return $best;
}
static $e tt_min_or_$m($ct *l, $e dflt) {
    if (l->len == 0) return dflt;
    $drop_default
    return tt_min_$m(l, 0);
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
