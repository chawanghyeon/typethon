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

static bool tt_jv_same(const tt_json *a, const tt_json *b) {
    if (tt_jv_numbers(a, b)) {
        if (a->big || b->big) return a->big && b->big && tt_json_same_text(a, b);
        if (tt_jv_whole(a) && tt_jv_whole(b)) return tt_jv_int(a) == tt_jv_int(b);
        return tt_jv_real(a) == tt_jv_real(b);
    }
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
            if (!tt_json_find(b, name.ptr, name.len, &other)) return false;
        }
        if (!tt_jv_same(&one, &other)) return false;
    }
    return true;
}

static bool tt_jv_before(const tt_json *a, const tt_json *b) {
    int64_t n = tt_jv_shorter(a, b);
    int c = n ? memcmp(a->ptr, b->ptr, (size_t)n) : 0;
    return c < 0 || (c == 0 && a->len < b->len);
}

static bool tt_jv_less(const tt_json *a, const tt_json *b, int line) {
    if (tt_jv_numbers(a, b)) {
        if (tt_jv_whole(a) && tt_jv_whole(b)) return tt_jv_int(a) < tt_jv_int(b);
        return tt_jv_real(a) < tt_jv_real(b);
    }
    if (a->kind == TT_JSON_STR && b->kind == TT_JSON_STR) return tt_jv_before(a, b);
    if (a->kind == TT_JSON_LIST && b->kind == TT_JSON_LIST && a->tuple == b->tuple) {
        int64_t n = tt_jv_shorter(a, b);
        for (int64_t i = 0; i < n; i++) {
            tt_json x = tt_json_at(a, i), y = tt_json_at(b, i);
            if (!tt_jv_same(&x, &y)) return tt_jv_less(&x, &y, line);
        }
        return a->len < b->len;
    }
    char msg[120];
    snprintf(msg, sizeof msg, "'<' not supported between instances of '%s' and '%s'", tt_model_kind(a), tt_model_kind(b));
    tt_raise(TT_TYPE_ERROR, msg, line);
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

static int64_t tt_jv_size(const tt_json *n, int line) {
    if (n->kind == TT_JSON_STR) return tt_count_chars(n->ptr, n->len);
    if (n->kind == TT_JSON_LIST || n->kind == TT_JSON_OBJECT) return n->len;
    tt_jv_raise(TT_TYPE_ERROR, "object of type '%s' has no len()", tt_model_kind(n), line);
    return 0;
}

static bool tt_jv_element(const tt_json *n, const tt_json *k, tt_json *found, tt_str *one, int line) {
    char msg[120];
    if (n->kind == TT_JSON_OBJECT) {
        if (k->kind == TT_JSON_STR && tt_json_find(n, k->ptr, k->len, found)) return true;
        tt_jv_key_error(k, line);
        return false;
    }
    if (n->kind != TT_JSON_LIST && n->kind != TT_JSON_STR) {
        tt_jv_raise(TT_TYPE_ERROR, "'%s' object is not subscriptable", tt_model_kind(n), line);
        return false;
    }
    const char *what = n->kind == TT_JSON_LIST ? tt_model_kind(n) : "string";
    if (k->kind != TT_JSON_INT && k->kind != TT_JSON_BOOL) {
        snprintf(msg, sizeof msg, "%s indices must be integers or slices, not %s", what, tt_model_kind(k));
        tt_raise(TT_TYPE_ERROR, msg, line);
        return false;
    }
    int64_t count = n->kind == TT_JSON_LIST ? n->len : tt_count_chars(n->ptr, n->len);
    int64_t i = tt_jv_position(k, count);
    if (i < 0 || i >= count) {
        tt_jv_raise(TT_INDEX_ERROR, "%s index out of range", what, line);
        return false;
    }
    if (n->kind == TT_JSON_LIST) {
        *found = tt_json_at(n, i);
        return true;
    }
    tt_str whole = tt_str_view(n->ptr, n->len);
    *one = tt_str_slice(&whole, i, i + 1);
    *found = (tt_json){.kind = TT_JSON_STR, .ptr = one->ptr, .len = one->len};
    return true;
}

static bool tt_jv_has(const tt_json *n, const tt_json *k, int line) {
    bool found = false;
    if (n->kind == TT_JSON_OBJECT) return k->kind == TT_JSON_STR && tt_json_find(n, k->ptr, k->len, NULL);
    if (n->kind == TT_JSON_LIST) {
        for (int64_t i = 0; !found && i < n->len; i++) {
            tt_json item = tt_json_at(n, i);
            found = tt_jv_same(&item, k);
        }
    } else if (n->kind == TT_JSON_STR && k->kind == TT_JSON_STR) {
        tt_str whole = tt_str_view(n->ptr, n->len), part = tt_str_view(k->ptr, k->len);
        found = tt_str_find_from(&whole, &part, 0) >= 0;
    } else if (n->kind == TT_JSON_STR) {
        tt_jv_raise(TT_TYPE_ERROR, "'in <string>' requires string as left operand, not %s", tt_model_kind(k), line);
    } else {
        tt_jv_raise(TT_TYPE_ERROR, "argument of type '%s' is not iterable", tt_model_kind(n), line);
    }
    return found;
}

static bool tt_jv_get(const tt_json *n, tt_str *key, tt_json *found, int line) {
    if (n->kind == TT_JSON_OBJECT) return tt_json_find(n, key->ptr, key->len, found);
    tt_jv_raise(TT_TYPE_ERROR, "'%s' object has no attribute 'get'", tt_model_kind(n), line);
    return false;
}

static tt_str tt_jv_key(const tt_json *n, int64_t i, int line) {
    if (n->kind != TT_JSON_OBJECT) {
        tt_jv_raise(TT_TYPE_ERROR, "'%s' object has no attribute 'keys'", tt_model_kind(n), line);
        return tt_no_str();
    }
    tt_json name = tt_json_name(n, i);
    return tt_str_new(name.ptr, name.len);
}

static tt_json tt_jv_value(const tt_json *n, int64_t i, int line) {
    if (n->kind == TT_JSON_OBJECT) return tt_json_at(n, i);
    tt_jv_raise(TT_TYPE_ERROR, "'%s' object has no attribute 'values'", tt_model_kind(n), line);
    return (tt_json){0};
}

static int64_t tt_jv_slot(const tt_json *n, const tt_json *k, int line) {
    if (!tt_jv_numeric(k) || k->kind == TT_JSON_FLOAT) {
        tt_jv_raise(TT_TYPE_ERROR, "list indices must be integers or slices, not %s", tt_model_kind(k), line);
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
    tt_jv_raise(TT_TYPE_ERROR, "'%s' object does not support item assignment", tt_model_kind(n), line);
}

static void tt_tree_put(tt_JsonTree *tree, const tt_JsonTree *key, const tt_JsonTree *with, int line) {
    tt_json n = tt_any_seen(tree), k = tt_any_seen(key);
    if (n.kind == TT_JSON_OBJECT) {
        bool named = k.kind == TT_JSON_STR && tt_any_find(tree->block, key) >= 0;
        if (!with && !named) tt_jv_key_error(&k, line);
        else if (k.kind != TT_JSON_STR) tt_jv_raise(TT_TYPE_ERROR, "an Any object has str keys, not %s", tt_model_kind(&k), line);
        else if (with) tt_any_set(tree, key, tt_copy_JsonTree(with));
        else tt_any_unset(tree, key);
    } else if (n.kind == TT_JSON_LIST && !n.tuple) {
        int64_t at = tt_jv_slot(&n, &k, line);
        if (at < 0) return;
        if (with) tt_any_replace(tree, at, tt_copy_JsonTree(with));
        else tt_any_remove(tree, at);
    } else if (with) {
        tt_tree_no_items(&n, line);
    } else {
        tt_jv_raise(TT_TYPE_ERROR, "'%s' object doesn't support item deletion", tt_model_kind(&n), line);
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
        tt_jv_raise(TT_ATTRIBUTE_ERROR, "'%s' object has no attribute 'update'", tt_model_kind(&n), line);
        return;
    }
    if (v.kind != TT_JSON_OBJECT) {
        tt_jv_raise(TT_TYPE_ERROR, "update() takes an object here, not %s", tt_model_kind(&v), line);
        return;
    }
    tt_JsonTree given = tt_copy_JsonTree(with);
    for (int64_t i = 0; i < given.block->len; i++)
        tt_any_set(tree, &given.block->items[2 * i], tt_copy_JsonTree(&given.block->items[2 * i + 1]));
    tt_drop_JsonTree(&given);
    tt_tree_deep(tree, line);
}

static void tt_tree_append(tt_JsonTree *tree, tt_JsonTree *item, int line) {
    tt_json n = tt_any_seen(tree);
    if (n.kind == TT_JSON_LIST && !n.tuple) tt_any_append(tree, tt_copy_JsonTree(item));
    else tt_jv_raise(TT_ATTRIBUTE_ERROR, "'%s' object has no attribute 'append'", tt_model_kind(&n), line);
    tt_tree_deep(tree, line);
}

static tt_JsonTree tt_tree_joined(tt_JsonTree *a, tt_JsonTree *b, tt_str *name, int line) {
    tt_json x = tt_any_seen(a);
    tt_json y = tt_any_seen(b);
    const tt_json *bad = x.kind != TT_JSON_OBJECT ? &x : y.kind != TT_JSON_OBJECT ? &y : NULL;
    tt_text msg = {0};
    for (int64_t i = 0; !bad && !msg.len && i < y.len; i++) {
        tt_json twice = tt_json_name(&y, i);
        if (!tt_json_find(&x, twice.ptr, twice.len, NULL)) continue;
        tt_json_puts(&msg, "() got multiple values for keyword argument '");
        tt_model_put(&msg, &twice);
        tt_json_puts(&msg, "'");
    }
    if (bad) tt_json_puts(&msg, "() argument after ** must be a mapping, not ");
    if (bad) tt_json_puts(&msg, tt_model_kind(bad));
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
    return tt_jv_before(x, y) ? -1 : tt_jv_before(y, x);
}

static tt_jv_place *tt_jv_order(const tt_json *n) {
    tt_jv_place *order = tt_alloc((size_t)tt_size(0, n->len, (int64_t)sizeof *order));
    for (int64_t i = 0; i < n->len; i++) order[i] = (tt_jv_place){tt_json_name(n, i), i};
    qsort(order, (size_t)n->len, sizeof *order, tt_jv_compare);
    return order;
}

static void tt_jv_dump(tt_text *o, const tt_json *n, int64_t indent, int64_t depth, bool ascii, bool sort) {
    if (n->kind == TT_JSON_STR) {
        if (ascii) tt_jv_ascii(o, n->ptr, n->len);
        else tt_json_put_str(o, n->ptr, n->len);
        return;
    }
    if (n->kind != TT_JSON_LIST && n->kind != TT_JSON_OBJECT) {
        tt_json_put_node(o, n, true);
        return;
    }
    bool list = n->kind == TT_JSON_LIST;
    if (n->len == 0) {
        tt_json_puts(o, list ? "[]" : "{}");
        return;
    }
    tt_jv_place *order = sort && !list ? tt_jv_order(n) : NULL;
    tt_text_byte(o, list ? '[' : '{');
    for (int64_t k = 0; k < n->len; k++) {
        int64_t i = order ? order[k].at : k;
        tt_json name = tt_json_name(n, i);
        tt_json item = tt_json_at(n, i);
        if (k) tt_text_byte(o, ',');
        if (k && indent == -1) tt_text_byte(o, ' ');
        if (indent >= 0) tt_jv_newline(o, indent, depth + 1);
        if (!list && ascii) tt_jv_ascii(o, name.ptr, name.len);
        else if (!list) tt_json_put_str(o, name.ptr, name.len);
        if (!list) tt_text_byte(o, ':');
        if (!list && indent != -2) tt_text_byte(o, ' ');
        tt_jv_dump(o, &item, indent, depth + 1, ascii, sort);
    }
    if (indent >= 0) tt_jv_newline(o, indent, depth);
    tt_text_byte(o, list ? ']' : '}');
    if (order) tt_free(order);
}

static bool tt_jv_finite(const tt_json *n, bool sort, double *found) {
    if (n->kind == TT_JSON_FLOAT) {
        *found = n->f;
        return isfinite(n->f);
    }
    if (n->kind != TT_JSON_LIST && n->kind != TT_JSON_OBJECT) return true;
    tt_jv_place *order = sort && n->kind == TT_JSON_OBJECT ? tt_jv_order(n) : NULL;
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
    tt_jv_raise(TT_VALUE_ERROR, shown ? "Out of range float values are not JSON compliant: %s"
                                      : "Out of range float values are not JSON compliant", number, line);
}

static tt_str tt_jv_dumps(const tt_json *n, int64_t indent, bool ascii, bool sort, int line) {
    tt_text out = {0};
    if (TT_ERROR_DETAILS && tt_jv_holds_kept(n))
        tt_raise(TT_TYPE_ERROR, "an object of a validation error is not JSON serializable", line);
    else tt_jv_dump(&out, n, indent, 0, ascii, sort);
    return tt_jv_made(&out);
}

static void tt_json_refuse(const tt_json_doc *doc, int line) {
    if (doc->code == TT_JE_DEPTH) {
        const char *kind = doc->text[doc->at] == '[' ? "array" : "object";
        tt_jv_raise(TT_RECURSION_ERROR, "maximum recursion depth exceeded while decoding a JSON %s from a unicode string", kind, line);
        return;
    }
    int64_t row, column;
    char tail[96];
    tt_text out = {0};
    tt_json_describe(doc, &out);
    tt_json_python_place(doc, &row, &column);
    long long at = (long long)tt_json_error_chars(doc);
    snprintf(tail, sizeof tail, ": line %lld column %lld (char %lld)", (long long)row, (long long)column, at);
    tt_json_puts(&out, tail);
    tt_str why = tt_text_str(&out);
    tt_raise_str(TT_J_S_O_N_DECODE_ERROR, why, line);
    tt_drop_str(&why);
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
    tt_jv_opaque(&n, line);
    return tt_jv_truth(&n);
}

static bool tt_tree_alike(tt_JsonTree *a, tt_JsonTree *b, int line) {
    (void)line;
    tt_json x = tt_any_seen(a);
    tt_json y = tt_any_seen(b);
    return tt_jv_same(&x, &y);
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

static tt_JsonTree tt_tree_value(tt_JsonTree *v, int64_t i, int line) {
    tt_json n = tt_any_seen(v), found = tt_jv_value(&n, i, line);
    return tt_any_of(&found);
}

static tt_JsonTree tt_tree_at(tt_JsonTree *v, int64_t i, int line) {
    tt_JsonTree at = tt_any_int(i);
    return tt_tree_item(v, &at, line);
}

static tt_str tt_tree_kind(tt_JsonTree *v, int line) {
    (void)line;
    tt_json n = tt_any_seen(v);
    const char *kind = tt_model_kind(&n);
    return tt_cstr_str(kind);
}

static bool tt_tree_is(tt_JsonTree *v, tt_str *kinds, int line) {
    tt_str name = tt_tree_kind(v, line);
    bool found = tt_str_find_from(kinds, &name, 0) >= 0;
    tt_drop_str(&name);
    return found;
}

static bool tt_tree_opaque(tt_JsonTree *v, int line) {
    (void)line;
    return v->kind == TT_JSON_KEPT;
}

static bool tt_tree_nested(tt_JsonTree *v, int line) {
    (void)line;
    return v->kind == TT_JSON_LIST || v->kind == TT_JSON_OBJECT;
}

static bool tt_tree_null(tt_JsonTree *v, int line) {
    (void)line;
    return v->kind == TT_JSON_NULL;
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
    tt_json n = tt_any_seen(v);
    return tt_jv_real(&n);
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
    tt_json n = tt_any_seen(tree);
    if (n.kind != TT_JSON_OBJECT)
        tt_jv_raise(TT_ATTRIBUTE_ERROR, "'%s' object has no attribute 'setdefault'", tt_model_kind(&n), line);
    else if (tt_any_find(tree->block, key) < 0)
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
    if (!tt_any_nested(tree)) {
        tt_tree_no_items(&n, line);
        return NULL;
    }
    if (n.kind == TT_JSON_OBJECT) {
        tt_any_block *b = tt_any_alone(tree);
        return &b->items[2 * tt_any_find(b, key) + 1];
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
