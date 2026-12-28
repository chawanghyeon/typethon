static bool tt_jv_numeric(const tt_json *n) {
    return n->kind == TT_JSON_BOOL || n->kind == TT_JSON_INT || n->kind == TT_JSON_FLOAT;
}

static bool tt_jv_whole(const tt_json *n) { return n->kind != TT_JSON_FLOAT && !n->big; }

static int64_t tt_jv_int(const tt_json *n) { return n->kind == TT_JSON_BOOL ? (int64_t)n->b : n->i; }

static double tt_jv_real(const tt_json *n) {
    if (n->kind == TT_JSON_FLOAT) return n->f;
    if (n->kind == TT_JSON_BOOL) return n->b ? 1.0 : 0.0;
    return n->big ? tt_json_strtod(n->ptr, n->len) : (double)n->i;
}

static bool tt_jv_numbers(const tt_json *a, const tt_json *b) { return tt_jv_numeric(a) && tt_jv_numeric(b); }

static int64_t tt_jv_shorter(const tt_json *a, const tt_json *b) { return a->len < b->len ? a->len : b->len; }

static const char *tt_jv_class(const tt_json *n) {
    if (!tt_json_typed(n)) return tt_model_kind(n);
    return tt_json_class(n).ptr;
}

static tt_json tt_jv_opened(const tt_json *n) {
    return tt_json_traits(n) & TT_KEPT_WRITES ? tt_json_at(n, TT_KEPT_JSON) : *n;
}

static void tt_jv_closed(const tt_json *n, int line) {
    const char *format = "a %s inside an `Any` is kept as its text: read it into a variable of its own type first";
    tt_raise_said(TT_TYPE_ERROR, line, format, tt_jv_class(n));
}

static bool tt_jv_same_kept(const tt_json *a, const tt_json *b, int line) {
    if (!tt_json_typed(a) || !tt_json_typed(b)) {
        const tt_json *kept = tt_json_typed(a) ? a : b, *other = kept == a ? b : a;
        if (tt_json_traits(kept) & TT_KEPT_FALSY && tt_jv_numeric(other)) tt_jv_closed(kept, line);
        return false;
    }
    tt_json name = tt_json_class(a), named = tt_json_class(b);
    if (!tt_json_same_text(&name, &named)) return false;
    tt_json shown = tt_json_at(a, TT_KEPT_REPR), other = tt_json_at(b, TT_KEPT_REPR);
    if (tt_json_same_text(&shown, &other)) return true;
    if (tt_json_traits(a) & TT_KEPT_LOOSE) tt_jv_closed(a, line);
    return false;
}

static int tt_jv_versus_texts(const char *a, int64_t n, const char *b, int64_t m) {
    bool below = a[0] == '-';
    if (below != (b[0] == '-')) return below ? -1 : 1;
    int c = n != m ? (n < m ? -1 : 1) : memcmp(a, b, (size_t)n);
    c = (c > 0) - (c < 0);
    return below ? -c : c;
}

static int tt_jv_versus_big(const tt_json *big, const tt_json *other) {
    int outside = big->ptr[0] == '-' ? -1 : 1;
    if (other->big) return tt_jv_versus_texts(big->ptr, big->len, other->ptr, other->len);
    if (tt_jv_whole(other)) return outside;
    if (isnan(other->f)) return 2;
    if (isinf(other->f)) return other->f > 0 ? -1 : 1;
    if (fabs(other->f) < 0x1p63) return outside;
    char text[DBL_MAX_10_EXP + 3];
    int n = snprintf(text, sizeof text, "%.0f", other->f);
    return tt_jv_versus_texts(big->ptr, big->len, text, n);
}

static int tt_jv_versus(const tt_json *a, const tt_json *b) {
    if (a->big) return tt_jv_versus_big(a, b);
    if (b->big) {
        int c = tt_jv_versus_big(b, a);
        return c == 2 ? 2 : -c;
    }
    if (tt_jv_whole(a) && tt_jv_whole(b)) {
        int64_t x = tt_jv_int(a), y = tt_jv_int(b);
        return (x > y) - (x < y);
    }
    if (tt_jv_whole(b)) return tt_cmp_fi(a->f, tt_jv_int(b));
    if (tt_jv_whole(a)) return tt_cmp_if(tt_jv_int(a), b->f);
    return isnan(a->f) || isnan(b->f) ? 2 : (a->f > b->f) - (a->f < b->f);
}

static bool tt_jv_same(const tt_json *left, const tt_json *right, int line) {
    tt_json x = tt_jv_opened(left), y = tt_jv_opened(right);
    const tt_json *a = &x, *b = &y;
    if (tt_json_typed(a) || tt_json_typed(b)) return tt_jv_same_kept(a, b, line);
    if (tt_jv_numbers(a, b)) return tt_jv_versus(a, b) == 0;
    if (a->kind != b->kind || a->tuple != b->tuple) return false;
    if (a->kind == TT_JSON_NULL) return true;
    if (a->kind == TT_JSON_STR) return tt_json_same_text(a, b);
    if (a->len != b->len) return false;
    for (int64_t i = 0; i < a->len; i++) {
        tt_json one = tt_json_at(a, i), other = {0};
        if (a->kind == TT_JSON_LIST) {
            other = tt_json_at(b, i);
        } else {
            tt_json name = tt_json_name(a, i);
            if (!tt_json_entry(b, &name, &other)) return false;
        }
        if (!tt_jv_same(&one, &other, line)) return false;
    }
    return true;
}

static bool tt_jv_before(const tt_json *a, const tt_json *b) {
    int64_t n = tt_jv_shorter(a, b);
    int c = n ? memcmp(a->ptr, b->ptr, (size_t)n) : 0;
    return c < 0 || (c == 0 && a->len < b->len);
}

static bool tt_jv_less(const tt_json *left, const tt_json *right, int line) {
    tt_json p = tt_jv_opened(left), q = tt_jv_opened(right);
    const tt_json *a = &p, *b = &q;
    if (tt_json_typed(a) || tt_json_typed(b)) {
        tt_jv_closed(tt_json_typed(a) ? a : b, line);
        return false;
    }
    if (tt_jv_numbers(a, b)) return tt_jv_versus(a, b) == -1;
    if (a->kind == TT_JSON_STR && b->kind == TT_JSON_STR) return tt_jv_before(a, b);
    if (a->kind == TT_JSON_LIST && b->kind == TT_JSON_LIST && a->tuple == b->tuple) {
        int64_t n = tt_jv_shorter(a, b);
        for (int64_t i = 0; i < n; i++) {
            tt_json x = tt_json_at(a, i), y = tt_json_at(b, i);
            if (!tt_jv_same(&x, &y, line)) return tt_jv_less(&x, &y, line);
        }
        return a->len < b->len;
    }
    tt_raise_said(TT_TYPE_ERROR, line, "'<' not supported between instances of '%s' and '%s'", tt_jv_class(left), tt_jv_class(right));
    return false;
}

static bool tt_jv_truth(const tt_json *n) {
    if (n->kind == TT_JSON_NULL) return false;
    if (n->kind == TT_JSON_BOOL) return n->b;
    if (n->kind == TT_JSON_INT) return n->big || n->i != 0;
    if (n->kind == TT_JSON_FLOAT) return n->f != 0.0;
    return n->len > 0;
}

static void tt_jv_key_error(const tt_json *k, int line) {
    if (k->kind == TT_JSON_STR) {
        tt_str s = tt_str_view(k->ptr, k->len);
        tt_key_error_str(&s, line);
        return;
    }
    tt_text shown = {0};
    tt_model_repr(&shown, k);
    tt_str text = tt_text_str(&shown);
    tt_raise_str(TT_KEY_ERROR, text, line);
    if (!tt_unwinding) tt_raised.key = TT_TUPLE_KEY;
    tt_drop_str(&text);
}

static int64_t tt_jv_position(const tt_json *k, int64_t count) {
    int64_t i = k->big ? INT64_MAX : tt_jv_int(k);
    return i < 0 ? i + count : i;
}

static bool tt_jv_opaque(const tt_json *n, int line) {
    bool opaque = n->kind == TT_JSON_KEPT && n->len < 2;
    if (opaque) tt_jv_kept(line);
    return opaque;
}

static bool tt_jv_holds_kept(const tt_json *n) {
    if (n->kind == TT_JSON_KEPT) return true;
    bool found = false, nested = n->kind == TT_JSON_LIST || n->kind == TT_JSON_OBJECT;
    for (int64_t i = 0; nested && !found && i < n->len; i++) {
        tt_json item = tt_json_at(n, i);
        found = tt_jv_holds_kept(&item);
    }
    return found;
}

static tt_str tt_jv_plain(const tt_json *n, int line) {
    tt_text out = {0};
    if (n->kind == TT_JSON_STR) return tt_str_new(n->ptr, n->len);
    if (n->kind != TT_JSON_KEPT) {
        tt_model_repr(&out, n);
    } else if (!tt_jv_opaque(n, line)) {
        tt_json text = tt_json_at(n, 1);
        tt_model_put(&out, &text);
    }
    return tt_jv_made(&out);
}

static int64_t tt_jv_size(const tt_json *given, int line) {
    tt_json open = tt_jv_opened(given);
    if (open.kind == TT_JSON_STR) return tt_count_chars(open.ptr, open.len);
    if (open.kind == TT_JSON_LIST || open.kind == TT_JSON_OBJECT) return open.len;
    tt_raise_said(TT_TYPE_ERROR, line, "object of type '%s' has no len()", tt_jv_class(given));
    return 0;
}

static const char *tt_jv_unhashable(const tt_json *key) {
    if (key->kind != TT_JSON_OBJECT && key->kind != TT_JSON_LIST) return NULL;
    const char *kind = key->tuple ? NULL : tt_jv_class(key);
    for (int64_t i = 0; key->tuple && !kind && i < key->len; i++) {
        tt_json part = tt_json_at(key, i), open = tt_jv_opened(&part);
        kind = tt_jv_unhashable(&open);
    }
    return kind;
}

static bool tt_jv_hashed(const tt_json *key, int line) {
    const char *kind = tt_jv_unhashable(key), *format = "cannot use '%s' as a dict key (unhashable type: '%s')";
    if (kind && TT_PYTHON >= 314) tt_raise_said(TT_TYPE_ERROR, line, format, tt_jv_class(key), kind);
    else if (kind) tt_raise_said(TT_TYPE_ERROR, line, "unhashable type: '%s'", kind);
    return kind == NULL;
}

static bool tt_jv_element(const tt_json *of, const tt_json *key, tt_json *found, tt_str *one, int line) {
    tt_json whole = tt_jv_opened(of), index = tt_jv_opened(key), *n = &whole, *k = &index;
    if (n->kind == TT_JSON_OBJECT) {
        if (!tt_jv_hashed(k, line)) return false;
        if (tt_json_entry(n, k, found)) return true;
        tt_jv_key_error(key, line);
        return false;
    }
    if (n->kind != TT_JSON_LIST && n->kind != TT_JSON_STR) {
        tt_raise_said(TT_TYPE_ERROR, line, "'%s' object is not subscriptable", tt_jv_class(of));
        return false;
    }
    const char *what = n->kind == TT_JSON_LIST ? tt_jv_class(n) : "string";
    if (k->kind != TT_JSON_INT && k->kind != TT_JSON_BOOL) {
        tt_raise_said(TT_TYPE_ERROR, line, "%s indices must be integers or slices, not %s", what, tt_jv_class(key));
        return false;
    }
    int64_t count = n->kind == TT_JSON_LIST ? n->len : tt_count_chars(n->ptr, n->len);
    int64_t i = tt_jv_position(k, count);
    if (i < 0 || i >= count) {
        tt_raise_said(TT_INDEX_ERROR, line, "%s index out of range", what);
        return false;
    }
    if (n->kind == TT_JSON_LIST) {
        *found = tt_json_at(n, i);
        return true;
    }
    tt_str letters = tt_str_view(n->ptr, n->len);
    *one = tt_str_slice(&letters, i, i + 1);
    *found = (tt_json){.kind = TT_JSON_STR, .ptr = one->ptr, .len = one->len};
    return true;
}

static bool tt_jv_has(const tt_json *in, const tt_json *key, int line) {
    bool found = false;
    tt_json all = tt_jv_opened(in), item = tt_jv_opened(key), *n = &all, *k = &item;
    if (n->kind == TT_JSON_OBJECT) return tt_jv_hashed(k, line) && tt_json_entry(n, k, NULL);
    if (n->kind == TT_JSON_LIST) {
        for (int64_t i = 0; !found && i < n->len; i++) {
            tt_json one = tt_json_at(n, i);
            found = tt_jv_same(&one, k, line);
        }
    } else if (n->kind == TT_JSON_STR && k->kind == TT_JSON_STR) {
        tt_str whole = tt_str_view(n->ptr, n->len), part = tt_str_view(k->ptr, k->len);
        found = tt_str_find_from(&whole, &part, 0) >= 0;
    } else if (n->kind == TT_JSON_STR) {
        tt_raise_said(TT_TYPE_ERROR, line, "'in <string>' requires string as left operand, not %s", tt_jv_class(key));
    } else {
        tt_raise_said(TT_TYPE_ERROR, line, "argument of type '%s' is not iterable", tt_jv_class(n));
    }
    return found;
}

static bool tt_jv_get(const tt_json *n, tt_str *key, tt_json *found, int line) {
    if (n->kind == TT_JSON_OBJECT) return tt_json_find(n, key->ptr, key->len, found);
    tt_raise_said(TT_TYPE_ERROR, line, "'%s' object has no attribute 'get'", tt_jv_class(n));
    return false;
}

static tt_str tt_jv_key(const tt_json *n, int64_t i, int line) {
    if (n->kind != TT_JSON_OBJECT) {
        tt_raise_said(TT_TYPE_ERROR, line, "'%s' object has no attribute 'keys'", tt_jv_class(n));
        return tt_no_str();
    }
    tt_json name = tt_json_name(n, i);
    if (name.kind == TT_JSON_STR) return tt_str_new(name.ptr, name.len);
    const char *format = "the keys of an `Any` are read as str, and this one is %s: write `for key in d:` and `d[key]`";
    tt_raise_said(TT_TYPE_ERROR, line, format, tt_jv_class(&name));
    return tt_no_str();
}

static tt_json tt_jv_value(const tt_json *n, int64_t i, int line) {
    if (n->kind == TT_JSON_OBJECT) return tt_json_at(n, i);
    tt_raise_said(TT_TYPE_ERROR, line, "'%s' object has no attribute 'values'", tt_jv_class(n));
    return (tt_json){0};
}

static int64_t tt_jv_slot(const tt_json *n, const tt_json *k, int line) {
    if (!tt_jv_numeric(k) || k->kind == TT_JSON_FLOAT) {
        tt_raise_said(TT_TYPE_ERROR, line, "list indices must be integers or slices, not %s", tt_jv_class(k));
        return -1;
    }
    int64_t i = tt_jv_position(k, n->len);
    if (i >= 0 && i < n->len) return i;
    tt_raise(TT_INDEX_ERROR, "list assignment index out of range", line);
    return -1;
}

static void tt_tree_deep(const tt_JsonTree *tree, int line) {
    if (tt_any_nested(tree) && tree->block->depth >= TT_DEPTH_HELD)
        tt_json_too_deep(line);
}

static void tt_tree_no_items(const tt_json *n, int line) {
    tt_raise_said(TT_TYPE_ERROR, line, "'%s' object does not support item assignment", tt_jv_class(n));
}

static void tt_tree_entry(tt_JsonTree *tree, const tt_JsonTree *key, const tt_JsonTree *with, int line) {
    tt_json k = tt_any_seen(key);
    if (!tt_jv_hashed(&k, line)) return;
    int64_t at = tt_any_find_key(tree->block, key);
    if (at < 0 && !with) {
        tt_jv_key_error(&k, line);
        return;
    }
    bool plain = k.kind != TT_JSON_FLOAT && k.kind <= TT_JSON_STR;
    if (at < 0 && !plain) {
        tt_raise_said(TT_TYPE_ERROR, line, "a dict in an `Any` has str, int, bool and None keys, not %s", tt_jv_class(&k));
        return;
    }
    tt_JsonTree name = tt_copy_JsonTree(at < 0 ? key : &tree->block->items[2 * at]);
    if (with) tt_any_set(tree, &name, tt_copy_JsonTree(with));
    else tt_any_unset(tree, &name);
    tt_drop_JsonTree(&name);
}

static void tt_tree_put(tt_JsonTree *tree, const tt_JsonTree *key, const tt_JsonTree *with, int line) {
    tt_json n = tt_any_seen(tree), k = tt_any_seen(key);
    if (n.kind == TT_JSON_OBJECT) {
        tt_tree_entry(tree, key, with, line);
    } else if (n.kind == TT_JSON_LIST && !n.tuple) {
        int64_t at = tt_jv_slot(&n, &k, line);
        if (at < 0) return;
        if (with) tt_any_replace(tree, at, tt_copy_JsonTree(with));
        else tt_any_remove(tree, at);
    } else if (with) {
        tt_tree_no_items(&n, line);
    } else {
        tt_raise_said(TT_TYPE_ERROR, line, "'%s' object doesn't support item deletion", tt_jv_class(&n));
    }
}

static void tt_tree_set(tt_JsonTree *tree, tt_JsonTree *key, tt_JsonTree *value, int line) {
    tt_tree_put(tree, key, value, line);
    tt_tree_deep(tree, line);
}

static void tt_tree_unset(tt_JsonTree *tree, tt_JsonTree *key, int line) { tt_tree_put(tree, key, NULL, line); }

static void tt_tree_update(tt_JsonTree *tree, tt_JsonTree *with, int line) {
    tt_json n = tt_any_seen(tree), v = tt_any_seen(with);
    if (n.kind != TT_JSON_OBJECT) {
        tt_raise_said(TT_ATTRIBUTE_ERROR, line, "'%s' object has no attribute 'update'", tt_jv_class(&n));
        return;
    }
    if (v.kind != TT_JSON_OBJECT) {
        tt_raise_said(TT_TYPE_ERROR, line, "update() takes an object here, not %s", tt_jv_class(&v));
        return;
    }
    tt_JsonTree given = tt_copy_JsonTree(with);
    for (int64_t i = 0; i < given.block->len; i++)
        tt_tree_entry(tree, &given.block->items[2 * i], &given.block->items[2 * i + 1], line);
    tt_drop_JsonTree(&given);
    tt_tree_deep(tree, line);
}

static void tt_tree_append(tt_JsonTree *tree, tt_JsonTree *item, int line) {
    tt_json n = tt_any_seen(tree);
    if (n.kind == TT_JSON_LIST && !n.tuple) tt_any_append(tree, tt_copy_JsonTree(item));
    else tt_raise_said(TT_ATTRIBUTE_ERROR, line, "'%s' object has no attribute 'append'", tt_jv_class(&n));
    tt_tree_deep(tree, line);
}

static tt_JsonTree tt_tree_joined(tt_JsonTree *a, tt_JsonTree *b, tt_str *name, int line) {
    tt_json x = tt_any_seen(a);
    tt_json y = tt_any_seen(b);
    const tt_json *bad = x.kind != TT_JSON_OBJECT ? &x : y.kind != TT_JSON_OBJECT ? &y : NULL;
    tt_text msg = {0};
    for (int64_t i = 0; !bad && !msg.len && i < y.len; i++) {
        tt_json twice = tt_json_name(&y, i);
        if (twice.kind != TT_JSON_STR || !tt_json_find(&x, twice.ptr, twice.len, NULL)) continue;
        tt_json_puts(&msg, "() got multiple values for keyword argument '");
        tt_model_put(&msg, &twice);
        tt_json_puts(&msg, "'");
    }
    if (bad) tt_json_puts(&msg, "() argument after ** must be a mapping, not ");
    if (bad) tt_json_puts(&msg, tt_jv_class(bad));
    if (msg.len) {
        tt_text whole = {0};
        tt_json_puts(&whole, "__main__.");
        tt_text_put(&whole, name->ptr, (size_t)name->len);
        tt_text_put(&whole, msg.ptr, msg.len);
        tt_free(msg.ptr);
        tt_raise_str(TT_TYPE_ERROR, tt_str_view(whole.ptr, (int64_t)whole.len), line);
        tt_free(whole.ptr);
        return (tt_JsonTree){0};
    }
    tt_JsonTree made = tt_copy_JsonTree(a);
    tt_tree_update(&made, b, line);
    return made;
}

static void tt_jv_ascii(tt_text *o, const char *p, int64_t n) {
    tt_text_byte(o, '"');
    for (int64_t i = 0; i < n;) {
        int64_t run = tt_json_run(p + i, n - i, tt_swar_fill(0x80));
        tt_text_put(o, p + i, (size_t)run);
        i += run;
        if (i == n) break;
        int64_t k = tt_utf8_width((unsigned char)p[i]);
        uint32_t cp = tt_utf8_decode(p + i, k);
        if (cp >= 0x10000) tt_json_put_escape(o, 0xd7c0 + (cp >> 10));
        tt_json_put_escape(o, cp >= 0x10000 ? 0xdc00 + (cp & 0x3ff) : cp);
        i += k;
    }
    tt_text_byte(o, '"');
}

static void tt_jv_newline(tt_text *o, int64_t indent, int64_t depth) {
    tt_text_byte(o, '\n');
    for (int64_t i = 0; i < indent * depth; i++) tt_text_byte(o, ' ');
}

typedef struct {
    tt_json name;
    int64_t at;
} tt_jv_place;

static int tt_jv_compare(const void *a, const void *b) {
    const tt_json *x = &((const tt_jv_place *)a)->name, *y = &((const tt_jv_place *)b)->name;
    return tt_jv_less(x, y, 0) ? -1 : tt_jv_less(y, x, 0);
}

static tt_jv_place *tt_jv_order(const tt_json *n, int line) {
    bool sorted = true;
    tt_jv_place *order = tt_alloc((size_t)tt_size(0, n->len, (int64_t)sizeof *order));
    for (int64_t i = 0; i < n->len; i++) order[i] = (tt_jv_place){tt_json_name(n, i), i};
    for (int64_t i = 1; !tt_unwinding && i < n->len; i++)
        if (tt_jv_less(&order[i].name, &order[i - 1].name, line)) sorted = false;
    if (!tt_unwinding && !sorted) qsort(order, (size_t)n->len, sizeof *order, tt_jv_compare);
    return order;
}

static void tt_jv_dump_one(tt_text *o, const tt_json *n, bool ascii, int line) {
    if (n->kind == TT_JSON_STR && ascii) tt_jv_ascii(o, n->ptr, n->len);
    else if (tt_json_typed(n)) tt_json_unwritten(n, line);
    else if (n->kind != TT_JSON_KEPT) tt_json_put_node(o, n, true);
    else tt_raise(TT_TYPE_ERROR, "an object of a validation error is not JSON serializable", line);
}

static void tt_jv_dump_name(tt_text *o, const tt_json *name, bool ascii, int line) {
    if (name->kind == TT_JSON_STR) {
        tt_jv_dump_one(o, name, ascii, line);
        return;
    }
    tt_text_byte(o, '"');
    tt_jv_dump_one(o, name, ascii, line);
    tt_text_byte(o, '"');
}

typedef struct {
    int64_t indent;
    bool ascii, sort;
    int line;
} tt_jv_style;

static void tt_jv_dump(tt_text *o, const tt_json *given, int64_t depth, const tt_jv_style *how) {
    tt_json open;
    const tt_json *n = given;
    if (given->kind == TT_JSON_KEPT) {
        open = tt_jv_opened(given);
        n = &open;
    }
    int64_t indent = how->indent;
    if (n->kind != TT_JSON_LIST && n->kind != TT_JSON_OBJECT) {
        tt_jv_dump_one(o, n, how->ascii, how->line);
        return;
    }
    bool list = n->kind == TT_JSON_LIST;
    if (n->len == 0) {
        tt_json_puts(o, list ? "[]" : "{}");
        return;
    }
    tt_jv_place *order = how->sort && !list ? tt_jv_order(n, how->line) : NULL;
    tt_text_byte(o, list ? '[' : '{');
    for (int64_t k = 0; !tt_unwinding && k < n->len; k++) {
        int64_t i = order ? order[k].at : k;
        tt_json name = tt_json_name(n, i);
        tt_json item = tt_json_at(n, i);
        if (k) tt_text_byte(o, ',');
        if (k && indent == -1) tt_text_byte(o, ' ');
        if (indent >= 0) tt_jv_newline(o, indent, depth + 1);
        if (!list) tt_jv_dump_name(o, &name, how->ascii, how->line);
        if (!list) tt_text_byte(o, ':');
        if (!list && indent != -2) tt_text_byte(o, ' ');
        tt_jv_dump(o, &item, depth + 1, how);
    }
    if (indent >= 0) tt_jv_newline(o, indent, depth);
    tt_text_byte(o, list ? ']' : '}');
    if (order) tt_free(order);
}

static bool tt_jv_finite(const tt_json *of, bool sort, double *found) {
    tt_json open = tt_jv_opened(of), *n = &open;
    if (n->kind == TT_JSON_FLOAT) {
        *found = n->f;
        return isfinite(n->f);
    }
    if (n->kind != TT_JSON_LIST && n->kind != TT_JSON_OBJECT) return true;
    tt_jv_place *order = sort && n->kind == TT_JSON_OBJECT ? tt_jv_order(n, 0) : NULL;
    bool finite = true;
    for (int64_t k = 0; finite && k < n->len; k++) {
        tt_json item = tt_json_at(n, order ? order[k].at : k);
        finite = tt_jv_finite(&item, sort, found);
    }
    if (order) tt_free(order);
    return finite;
}

static void tt_tree_finite(tt_JsonTree *tree, bool sort, bool shown, int line) {
    tt_json n = tt_any_seen(tree);
    double found = 0.0;
    if (tt_jv_finite(&n, sort, &found)) return;
    char number[64];
    tt_format_float(number, sizeof number, found);
    tt_raise_said(TT_VALUE_ERROR, line, shown ? "Out of range float values are not JSON compliant: %s"
                                      : "Out of range float values are not JSON compliant", number);
}

static tt_str tt_jv_dumps(const tt_json *n, int64_t indent, bool ascii, bool sort, int line) {
    tt_text out = {0};
    if (!tt_indent_fits(indent, line)) return tt_no_str();
    tt_jv_style how = {indent, ascii, sort, line};
    tt_jv_dump(&out, n, 0, &how);
    return tt_jv_made(&out);
}

typedef struct {
    int64_t row, column, at;
} tt_json_spot;

static void tt_json_said(tt_str *why, tt_str *text, tt_json_spot spot, int line) {
    if (tt_unwinding) return;
    (void)text;
    tt_raise_said(TT_J_S_O_N_DECODE_ERROR, line, "%.*s: line %lld column %lld (char %lld)", (int)why->len, why->ptr,
                  (long long)spot.row, (long long)spot.column, (long long)spot.at);
    TT_GIVE("(s#s#n)", why->ptr, why->len, text->ptr, text->len, spot.at);
}

static void tt_json_refuse(const tt_json_doc *doc, int line) {
    if (doc->code == TT_JE_DEPTH) {
        const char *kind = doc->text[doc->at] == '[' ? "array" : "object";
        tt_raise_said(TT_RECURSION_ERROR, line, "maximum recursion depth exceeded while decoding a JSON %s from a unicode string", kind);
        return;
    }
    int64_t row, column;
    tt_text out = {0};
    tt_json_describe(doc, &out);
    tt_json_python_place(doc, &row, &column);
    tt_str why = tt_text_str(&out), text = {(char *)doc->text, doc->text_len, -1};
    tt_json_said(&why, &text, (tt_json_spot){row, column, tt_json_error_chars(doc)}, line);
    tt_drop_str(&why);
}

static void tt_tree_refuse(tt_str *why, tt_str *text, int64_t at, int line) {
    tt_json_spot spot = {1, 1, at};
    for (int64_t i = 0, seen = 0; i < text->len; i++) {
        if (((unsigned char)text->ptr[i] & 0xC0) == 0x80) continue;
        if (seen++ == at) break;
        spot.column = text->ptr[i] == '\n' ? 1 : spot.column + 1;
        spot.row += text->ptr[i] == '\n';
    }
    tt_json_said(why, text, spot, line);
}

static tt_JsonTree tt_tree_of(tt_str *text, int line) {
    tt_json_doc doc;
    tt_JsonTree made = {0};
    if (!tt_json_parse_into(text, &doc, false, TT_DEPTH_HELD, &made))
        tt_json_too_deep(line);
    return made;
}

static tt_str tt_tree_text(tt_JsonTree *v, int line) {
    (void)line;
    tt_text out = {0};
    tt_json n = tt_any_seen(v);
    tt_json_put_node(&out, &n, true);
    return tt_text_str(&out);
}

static tt_str tt_tree_plain(tt_JsonTree *v, int line) {
    tt_json n = tt_any_seen(v);
    return tt_jv_plain(&n, line);
}

static tt_str tt_tree_shown(tt_JsonTree *v, int line) {
    (void)line;
    tt_text out = {0};
    tt_json n = tt_any_seen(v);
    tt_model_repr(&out, &n);
    return tt_jv_made(&out);
}

static tt_JsonTree tt_tree_tuple(tt_JsonTree *list, int line) {
    (void)line;
    return tt_any_tupled(tt_copy_JsonTree(list));
}

static bool tt_tree_zoned(const tt_JsonTree *shown) {
    int64_t n;
    const char *text = tt_any_chars(shown, &n);
    return memchr(text, '\'', (size_t)n) || strstr(text, "fold=1");
}

static tt_JsonTree tt_tree_errors(tt_str *text, int line) {
    tt_JsonTree made = tt_tree_of(text, line), loc = tt_any_string(TT_JSON_STR, "loc", 3);
    for (int64_t i = 0; made.kind == TT_JSON_LIST && i < made.block->len; i++) {
        tt_any_block *error = made.block->items[i].block;
        int64_t at = tt_any_find(error, &loc);
        if (at >= 0) error->items[2 * at + 1] = tt_any_tupled(error->items[2 * at + 1]);
    }
    return made;
}

static int64_t tt_tree_size(tt_JsonTree *v, int line) {
    tt_json n = tt_any_seen(v);
    return tt_jv_size(&n, line);
}

static bool tt_tree_truthy(tt_JsonTree *v, int line) {
    tt_json n = tt_any_seen(v);
    tt_json open = tt_jv_opened(&n);
    if (tt_json_traits(&n) & TT_KEPT_FALSY) tt_jv_closed(&n, line);
    tt_jv_opaque(&n, line);
    return tt_jv_truth(&open);
}

static bool tt_tree_alike(tt_JsonTree *a, tt_JsonTree *b, int line) {
    tt_json x = tt_any_seen(a);
    tt_json y = tt_any_seen(b);
    return tt_jv_same(&x, &y, line);
}

static bool tt_tree_less(tt_JsonTree *a, tt_JsonTree *b, int line) {
    tt_json x = tt_any_seen(a);
    tt_json y = tt_any_seen(b);
    return tt_jv_less(&x, &y, line);
}

static bool tt_tree_has(tt_JsonTree *v, tt_JsonTree *key, int line) {
    tt_json n = tt_any_seen(v), k = tt_any_seen(key);
    return tt_jv_has(&n, &k, line);
}

static tt_JsonTree tt_tree_item(tt_JsonTree *v, tt_JsonTree *key, int line) {
    tt_json n = tt_any_seen(v), k = tt_any_seen(key), found = {0};
    tt_str one = tt_no_str();
    if (!tt_jv_element(&n, &k, &found, &one, line)) return (tt_JsonTree){0};
    tt_JsonTree made = tt_any_of(&found);
    tt_drop_str(&one);
    return made;
}

static tt_JsonTree tt_tree_get(tt_JsonTree *v, tt_str *key, tt_JsonTree *fallback, int line) {
    tt_json n = tt_any_seen(v), found = {0};
    return tt_jv_get(&n, key, &found, line) ? tt_any_of(&found) : tt_copy_JsonTree(fallback);
}

static tt_JsonTree tt_tree_find(tt_JsonTree *v, tt_str *key, int line) {
    tt_JsonTree none = {0};
    return tt_tree_get(v, key, &none, line);
}

static tt_str tt_tree_key(tt_JsonTree *v, int64_t i, int line) {
    tt_json n = tt_any_seen(v);
    return tt_jv_key(&n, i, line);
}

static tt_JsonTree tt_tree_name(tt_JsonTree *v, int64_t i, int line) {
    (void)line;
    tt_json n = tt_any_seen(v), name = tt_json_name(&n, i);
    return tt_any_of(&name);
}

static tt_JsonTree tt_tree_value(tt_JsonTree *v, int64_t i, int line) {
    tt_json n = tt_any_seen(v), found = tt_jv_value(&n, i, line);
    return tt_any_of(&found);
}

static tt_JsonTree tt_tree_at(tt_JsonTree *v, int64_t i, int line) {
    tt_JsonTree at = tt_any_int(i);
    return tt_tree_item(v, &at, line);
}

static tt_str tt_tree_class(tt_JsonTree *v, int line) {
    (void)line;
    tt_json n = tt_any_seen(v);
    return tt_fixed_str(tt_jv_class(&n));
}

static tt_str tt_tree_kind(tt_JsonTree *v, int line) {
    tt_json n = tt_any_seen(v);
    if (!tt_json_typed(&n)) return tt_tree_class(v, line);
    if (tt_json_traits(&n) & TT_KEPT_STANDS) return tt_tree_class(&v->block->items[TT_KEPT_JSON], line);
    tt_jv_closed(&n, line);
    return tt_no_str();
}

static bool tt_tree_listed(const tt_str *kinds, const char *name, int64_t n) {
    const char *at = kinds->ptr, *end = at + kinds->len;
    while (at < end) {
        const char *next = memchr(at, '|', (size_t)(end - at));
        const char *stop = next ? next : end;
        if (stop - at == n && memcmp(at, name, (size_t)n) == 0) return true;
        at = stop + 1;
    }
    return false;
}

static bool tt_tree_is(tt_JsonTree *v, tt_str *kinds, int line) {
    tt_json n = tt_any_seen(v);
    bool exact = kinds->len > 5 && memcmp(kinds->ptr, "type ", 5) == 0;
    bool typed = tt_json_typed(&n);
    int64_t traits = tt_json_traits(&n);
    if (typed && exact) return false;
    if (typed) {
        tt_json owner = tt_json_at(&n, TT_KEPT_CLASS);
        if (tt_tree_listed(kinds, owner.ptr, owner.len)) return true;
        if (!(traits & TT_KEPT_WRITES)) return false;
    }
    tt_str name = tt_tree_class(typed ? &v->block->items[TT_KEPT_JSON] : v, line);
    tt_str listed = tt_str_view(kinds->ptr + (exact ? 5 : 0), kinds->len - (exact ? 5 : 0));
    bool found = tt_tree_listed(&listed, name.ptr, name.len);
    tt_drop_str(&name);
    if (found && typed && !(traits & TT_KEPT_STANDS)) tt_jv_closed(&n, line);
    return found;
}

static bool tt_tree_opaque(tt_JsonTree *v, int line) {
    (void)line;
    tt_json n = tt_any_seen(v);
    return n.kind == TT_JSON_KEPT && !tt_json_typed(&n);
}

static bool tt_tree_nested(tt_JsonTree *v, int line) {
    (void)line;
    return v->kind == TT_JSON_LIST || v->kind == TT_JSON_OBJECT;
}

static bool tt_tree_null(tt_JsonTree *v, int line) {
    (void)line;
    return v->kind == TT_JSON_NULL;
}

static void tt_tree_open(tt_JsonTree *v, bool texts, int line) {
    tt_json n = tt_any_seen(v);
    bool writes = tt_json_traits(&n) & TT_KEPT_WRITES;
    if (tt_json_typed(&n) && !writes && !texts) {
        const char *format = "`default` is not called for a %s that `asdict` gave: write `default=str`, or put the text in the dict first";
        tt_raise_said(TT_TYPE_ERROR, line, format, tt_jv_class(&n));
        return;
    }
    if (tt_json_typed(&n)) tt_any_put(v, tt_copy_JsonTree(&v->block->items[writes ? TT_KEPT_JSON : TT_KEPT_STR]));
    if (!tt_any_nested(v)) return;
    bool object = v->kind == TT_JSON_OBJECT;
    tt_any_block *b = tt_any_owned(v);
    for (int64_t i = 0; !tt_unwinding && i < b->len; i++) tt_tree_open(&b->items[object ? 2 * i + 1 : i], texts, line);
}

static tt_JsonTree tt_tree_texts(tt_JsonTree *v, bool texts, int line) {
    tt_json n = tt_any_seen(v);
    tt_JsonTree made = tt_copy_JsonTree(v);
    if (tt_jv_holds_kept(&n)) tt_tree_open(&made, texts, line);
    if (!tt_unwinding) return made;
    tt_drop_JsonTree(&made);
    return (tt_JsonTree){0};
}

static tt_str tt_tree_dumps(tt_JsonTree *v, int64_t indent, bool ascii, bool sort, int line) {
    tt_json n = tt_any_seen(v);
    return tt_jv_dumps(&n, indent, ascii, sort, line);
}

static tt_JsonTree tt_tree_loads(tt_str *text, int line) {
    tt_json_doc doc;
    tt_JsonTree made = {0};
    if (!tt_json_parse_into(text, &doc, true, TT_DEPTH_PYTHON, &made)) tt_json_refuse(&doc, line);
    return made;
}

static bool tt_tree_keyed(tt_JsonTree *v, tt_str *key, int line) {
    tt_json n = tt_any_seen(v);
    return tt_jv_get(&n, key, NULL, line);
}

static tt_JsonTree tt_tree_same(tt_JsonTree *v, int line) {
    (void)line;
    return tt_copy_JsonTree(v);
}

static tt_str tt_web_dumps(tt_str *json, int64_t indent, bool ascii, bool sort, int line) {
    tt_json_doc doc = {0};
    tt_str made = tt_jv_dumps(tt_jv(json, &doc, line), indent, ascii, sort, line);
    tt_json_free(&doc);
    return made;
}

static double tt_tree_real(tt_JsonTree *v, int line) {
    (void)line;
    tt_json n = tt_any_seen(v), open = tt_jv_opened(&n);
    return tt_jv_real(&open);
}

static bool tt_tree_within(tt_JsonTree *v, tt_JsonTree *key, int line) {
    (void)line;
    tt_json k = tt_any_seen(key), n = tt_any_seen(v);
    int64_t i = tt_jv_numeric(&k) ? tt_jv_position(&k, n.len) : 0;
    return i >= 0 && i < n.len;
}

static void tt_tree_insert(tt_JsonTree *tree, int64_t at, tt_JsonTree *item, int line) {
    tt_tree_append(tree, item, line);
    tt_any_block *b = tree->block;
    int64_t last = b->len - 1, i = at < 0 ? at + last : at;
    i = i < 0 ? 0 : i > last ? last : i;
    tt_JsonTree moved = b->items[last];
    memmove(&b->items[i + 1], &b->items[i], (size_t)(last - i) * sizeof(tt_JsonTree));
    b->items[i] = moved;
}

static const tt_JsonTree *tt_tree_entered(tt_JsonTree *tree, const tt_JsonTree *entry, int line) {
    tt_JsonTree *key = &entry->block->items[0];
    if (entry->block->len == 1) return key;
    tt_json n = tt_any_seen(tree);
    if (n.kind != TT_JSON_OBJECT)
        tt_raise_said(TT_ATTRIBUTE_ERROR, line, "'%s' object has no attribute 'setdefault'", tt_jv_class(&n));
    else if (tt_any_find_key(tree->block, key) < 0)
        tt_tree_set(tree, key, &entry->block->items[1], line);
    return n.kind == TT_JSON_OBJECT ? key : NULL;
}

static tt_JsonTree *tt_tree_step(tt_JsonTree *tree, const tt_JsonTree *key, int line) {
    if (key->kind == TT_JSON_LIST) key = tt_tree_entered(tree, key, line);
    if (!key) return NULL;
    tt_json n = tt_any_seen(tree), k = tt_any_seen(key), found = {0};
    tt_str one = tt_no_str();
    bool there = tt_jv_element(&n, &k, &found, &one, line);
    tt_drop_str(&one);
    if (!there) return NULL;
    if (tree->kind == TT_JSON_KEPT) {
        tt_jv_closed(&n, line);
        return NULL;
    }
    if (!tt_any_nested(tree)) {
        tt_tree_no_items(&n, line);
        return NULL;
    }
    if (n.kind == TT_JSON_OBJECT) {
        tt_any_block *b = tt_any_alone(tree);
        return &b->items[2 * tt_any_find_key(b, key) + 1];
    }
    return &tt_any_owned(tree)->items[tt_jv_position(&k, n.len)];
}

static const tt_JsonTree *tt_tree_path(const tt_JsonTree *path, int64_t *n) {
    bool many = path->kind == TT_JSON_LIST;
    *n = many ? path->block->len : 1;
    return many ? path->block->items : path;
}

static tt_JsonTree tt_tree_take(tt_JsonTree *tree, tt_JsonTree *path, int line) {
    int64_t n;
    const tt_JsonTree *keys = tt_tree_path(path, &n);
    for (int64_t i = 0; tree && i < n; i++) tree = tt_tree_step(tree, &keys[i], line);
    tt_JsonTree taken = tree ? *tree : (tt_JsonTree){0};
    if (tree) *tree = (tt_JsonTree){0};
    return taken;
}

static void tt_tree_lay(tt_JsonTree *tree, const tt_JsonTree *keys, int64_t n, const tt_JsonTree *item, int line) {
    if (n == 0) {
        *tree = tt_copy_JsonTree(item);
        return;
    }
    tt_JsonTree *part = tt_tree_step(tree, keys, line);
    if (!part) return;
    tt_tree_lay(part, keys + 1, n - 1, item, line);
    tt_any_deepen(tree->block, part);
}

static void tt_tree_place(tt_JsonTree *tree, tt_JsonTree *path, tt_JsonTree *item, int line) {
    int64_t depth;
    const tt_JsonTree *first = tt_tree_path(path, &depth);
    tt_tree_lay(tree, first, depth, item, line);
    tt_tree_deep(tree, line);
}

typedef struct tt_lent {
    struct tt_lent *older;
    void *value;
    void (*drop)(void *);
} tt_lent;

static TT_THREAD tt_lent *tt_lents;

static void tt_lend(void *value, void (*drop)(void *)) {
    tt_lent *held = tt_alloc(sizeof(tt_lent));
    *held = (tt_lent){tt_lents, value, drop};
    tt_lents = held;
}

static void *tt_lent_copy(const void *value, size_t size) {
    void *copy = memcpy(tt_alloc(size), value, size);
    tt_lend(copy, tt_free);
    return copy;
}

static void tt_lent_back(const tt_lent *oldest) {
    while (tt_lents != oldest) {
        tt_lent *held = tt_lents;
        tt_lents = held->older;
        held->drop(held->value);
        tt_free(held);
    }
}

static tt_JsonTree tt_lent_tree(void *value, const char *name) {
    tt_JsonTree shown = tt_any_string(TT_JSON_STR, name, (int64_t)strlen(name));
    tt_JsonTree parts[TT_KEPT_PARTS] = {
        shown,
        tt_copy_JsonTree(&shown),
        tt_any_int((int64_t)(intptr_t)value),
        tt_copy_JsonTree(&shown),
        tt_any_int(TT_KEPT_LENT),
        tt_copy_JsonTree(&shown),
    };
    return tt_any_listed(TT_JSON_KEPT, parts, TT_KEPT_PARTS);
}
