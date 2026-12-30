//// table
static int64_t tt_shash_$m($e *k) {
    int64_t h;
    $hash
    return h;
}
static bool tt_sprobe_$m($ct *s, $e *k, int64_t h, int64_t *slot) {
    uint64_t mask = (uint64_t)s->keys.len - 1, perturb = (uint64_t)h, i = (uint64_t)h & mask;
    int64_t free = -1;
    for (;;) {
        uint64_t last = i + 9 <= mask ? i + 9 : i;
        for (uint64_t j = i; j <= last; j++) {
            if (!s->live[j]) {
                *slot = free >= 0 ? free : (int64_t)j;
                return false;
            }
            if (s->live[j] == 2) free = (int64_t)j;
            else if (s->hashes[j] == h && $same(&s->keys.data[j], k)) {
                *slot = (int64_t)j;
                return true;
            }
        }
        perturb >>= 5;
        i = (i * 5 + 1 + perturb) & mask;
    }
}
static int64_t tt_nth_$m($ct *s, int64_t i) {
    int64_t j = 0;
    for (;; j++)
        if (s->live[j] == 1 && i-- == 0) return j;
}
static void tt_sput_$m($ct *s, int64_t j, $e k, int64_t h) {
    s->keys.data[j] = k;
    s->hashes[j] = h;
    s->live[j] = 1;
}
static void tt_stable_$m($ct *s, int64_t n) {
    s->keys = tt_new_$lm(n);
    s->keys.len = n;
    s->hashes = tt_alloc((size_t)tt_size(0, n, sizeof(int64_t)));
    s->live = tt_alloc((size_t)tt_size(0, n, 1));
    memset(s->live, 0, (size_t)n);
}
static void tt_sresize_$m($ct *s, int64_t minused) {
    int64_t n = tt_grown(0, minused + 1, 8);
    if (n == 8 && s->keys.len == 8 && s->fill == s->used) return;
    $ct o = *s;
    tt_stable_$m(s, n);
    s->fill = s->used;
    TT_EACH_LIVE(&o, j) {
        int64_t at;
        tt_sprobe_$m(s, &o.keys.data[j], o.hashes[j], &at);
        tt_sput_$m(s, at, o.keys.data[j], o.hashes[j]);
    }
    tt_free(o.keys.data);
    tt_free(o.hashes);
    tt_free(o.live);
}
static void tt_add_$m($ct *s, $e k) {
    if (!s->keys.len) tt_sresize_$m(s, 0);
    int64_t h = tt_shash_$m(&k), j;
    if (tt_sprobe_$m(s, &k, h, &j)) {
        $drop_new
        return;
    }
    bool unused = !s->live[j];
    tt_sput_$m(s, j, k, h);
    s->used++;
    if (unused && ++s->fill * 5 >= (s->keys.len - 1) * 3) tt_sresize_$m(s, s->used > 50000 ? s->used * 2 : s->used * 4);
}
static bool tt_shas_$m($ct *s, $e *k) {
    int64_t j;
    return s->keys.len && tt_sprobe_$m(s, k, tt_shash_$m(k), &j);
}
static bool tt_has_$m($ct *s, $karg) { return tt_shas_$m(s, $kptr); }
static bool tt_sdel_$m($ct *s, $e *k) {
    int64_t j;
    if (!s->keys.len || !tt_sprobe_$m(s, k, tt_shash_$m(k), &j)) return false;
    $drop_key
    s->live[j] = 2;
    s->used--;
    return true;
}
static void tt_discard_$m($ct *s, $karg) { tt_sdel_$m(s, $kptr); }
static void tt_remove_$m($ct *s, $karg, int line) {
    if (!tt_sdel_$m(s, $kptr)) tt_key_error_$em(k, line);
}
static $e tt_pop_$m($ct *s, int line) {
    if (!s->used) {
        tt_empty_pop(line);
        return ($e){0};
    }
    uint64_t mask = (uint64_t)s->keys.len - 1, j = (uint64_t)s->finger & mask;
    while (s->live[j] != 1) j = (j + 1) & mask;
    s->live[j] = 2;
    s->used--;
    s->finger = (int64_t)j + 1;
    return s->keys.data[j];
}
static void tt_drop_$m($ct *s) {
    for (int64_t j = 0; j < s->keys.len; j++) {
        $drop_live
    }
    tt_free(s->keys.data);
    tt_free(s->hashes);
    tt_free(s->live);
}
static void tt_sreplace_$m($ct *s, $ct r) {
    int64_t finger = s->finger;
    tt_drop_$m(s);
    *s = r;
    s->finger = finger;
}
static void tt_clear_$m($ct *s) { tt_sreplace_$m(s, ($ct){0}); }
static void tt_sroom_$m($ct *s, int64_t more) {
    if (!s->keys.len) tt_sresize_$m(s, 0);
    if ((s->fill + more) * 5 >= (s->keys.len - 1) * 3) tt_sresize_$m(s, (s->used + more) * 2);
}
static void tt_merge_$m($ct *s, $ct *o) {
    if (s == o || !o->used) return;
    tt_sroom_$m(s, o->used);
    if (s->fill) {
        TT_EACH_LIVE(o, j) {
            $e *k = &o->keys.data[j];
            tt_add_$m(s, $own);
        }
        return;
    }
    bool same = s->keys.len == o->keys.len && o->fill == o->used;
    TT_EACH_LIVE(o, j) {
        $e *k = &o->keys.data[j];
        $e v = $own;
        int64_t at = j;
        if (!same) tt_sprobe_$m(s, &v, o->hashes[j], &at);
        tt_sput_$m(s, at, v, o->hashes[j]);
    }
    s->fill = s->used = o->used;
}
static $ct tt_merged_$m($ct *o) {
    $ct s = {0};
    tt_merge_$m(&s, o);
    return s;
}
static $ct tt_clone_$m($ct *o) {
    $ct s = *o;
    if (!o->keys.len) return s;
    tt_stable_$m(&s, o->keys.len);
    memcpy(s.hashes, o->hashes, (size_t)o->keys.len * sizeof(int64_t));
    memcpy(s.live, o->live, (size_t)o->keys.len);
    for (int64_t j = 0; j < o->keys.len; j++) {
        if (o->live[j] != 1) continue;
        $e *k = &o->keys.data[j];
        s.keys.data[j] = $own;
    }
    return s;
}
static $ct tt_rebuilt_$m($ct *o) {
    $ct s = {0};
    TT_EACH_LIVE(o, j) {
        $e *k = &o->keys.data[j];
        tt_add_$m(&s, $own);
    }
    return s;
}
static $ct tt_copy_$m($ct *o) { return tt_rebuilds_sets ? tt_rebuilt_$m(o) : $copied; }
static void tt_pour_$m($ct *s, $lt *o, const bool *gone, int64_t used) {
    if (used) tt_sroom_$m(s, used);
    for (int64_t j = 0; j < o->len; j++) {
        if (gone && gone[j]) continue;
        $e *k = &o->data[j];
        tt_add_$m(s, $own);
    }
}
static $ct tt_poured_$m($lt *o, const bool *gone, int64_t used) {
    $ct s = {0};
    tt_pour_$m(&s, o, gone, used);
    return s;
}
static $ct tt_sfrom_list_$m($lt *o) { return tt_poured_$m(o, NULL, 0); }
static void tt_repr_$m($ct *s) {
    if (!s->used) {
        tt_out_text("$empty");
        return;
    }
    tt_out_text("$open");
    bool first = true;
    TT_EACH_LIVE(s, j) {
        if (!first) tt_out_text(", ");
        first = false;
        $repr_key
    }
    tt_out_text("$close");
}
static void tt_sprune_$m($ct *s) {
    if (s->fill - s->used > (s->keys.len - 1) / 4) tt_sresize_$m(s, s->used > 50000 ? s->used * 2 : s->used * 4);
}

//// frozen rebuilt
static $ct tt_looped_$m($ct *o) { return tt_rebuilt_$m(o); }
static $ct tt_frozen_$m($ct *o) {
    $ct r = tt_rebuilt_$m(o);
    $ct s = tt_merged_$m(&r);
    tt_drop_$m(&r);
    return s;
}

//// frozen
static $ct tt_looped_$m($ct *o) { return tt_clone_$m(o); }
static $ct tt_frozen_$m($ct *o) { return tt_merged_$m(o); }

//// listed
static $ct tt_frozen_listed_$m($e *items, int64_t n, bool displayed) {
    $ct s = {0};
    for (int64_t i = 0; i < n; i++) tt_add_$m(&s, items[i]);
    if (!displayed) return s;
    $ct r = tt_frozen_$m(&s);
    tt_drop_$m(&s);
    return r;
}

//// key views
static $ct tt_keys_or_$m($ct s, $ct *o) {
    tt_merge_$m(&s, o);
    return s;
}
static $ct tt_keys_or_view_$m($ct s, $lt *o, const bool *gone, int64_t used) {
    tt_pour_$m(&s, o, gone, 0);
    return s;
}
static $ct tt_keys_sub_$m($ct s, $ct *o) {
    tt_difference_update_$m(&s, o);
    return s;
}
static $ct tt_keys_sub_view_$m($ct s, $lt *o, const bool *gone, int64_t used) {
    $ct t = tt_poured_$m(o, gone, 0);
    s = tt_keys_sub_$m(s, &t);
    tt_drop_$m(&t);
    return s;
}
static $ct tt_keys_xor_$m($ct s, $ct *o) {
    tt_symmetric_difference_update_$m(&s, o);
    return s;
}
static $ct tt_keys_xor_view_$m($ct s, $lt *o, const bool *gone, int64_t used) {
    $ct t = tt_poured_$m(o, gone, 0);
    s = tt_keys_xor_$m(s, &t);
    tt_drop_$m(&t);
    return s;
}
static $ct tt_keys_kept_$m($lt *o, const bool *gone, $ct *in) {
    $ct r = {0};
    for (int64_t j = 0; j < o->len; j++) {
        if (gone && gone[j]) continue;
        $e *k = &o->data[j];
        if (tt_shas_$m(in, k)) tt_add_$m(&r, $own);
    }
    return r;
}
static $ct tt_keys_and_$m($lt *a, const bool *gone, int64_t used, $ct *o, bool frozen) {
    if (!frozen && o->used >= used) return tt_keys_kept_$m(a, gone, o);
    $ct r = {0}, t = tt_poured_$m(a, gone, used);
    TT_EACH_LIVE(o, j) {
        $e *k = &o->keys.data[j];
        if (tt_shas_$m(&t, k)) tt_add_$m(&r, $own);
    }
    tt_drop_$m(&t);
    return r;
}
static $ct tt_keys_and_view_$m($lt *a, const bool *ag, int64_t an, $lt *b, const bool *bg, int64_t bn) {
    bool first = bn > an;
    $ct t = first ? tt_poured_$m(b, bg, bn) : tt_poured_$m(a, ag, an);
    $ct r = first ? tt_keys_kept_$m(a, ag, &t) : tt_keys_kept_$m(b, bg, &t);
    tt_drop_$m(&t);
    return r;
}
