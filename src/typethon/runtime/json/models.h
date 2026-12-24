#if TT_ERROR_DETAILS
static void tt_model_hold(int which, tt_str text);
static tt_str tt_model_caught(tt_str *shown, tt_str *text, int line);
#endif

static void tt_model_put_caught(tt_text *out, tt_exception *caught) {
#if TT_ERROR_DETAILS
    tt_text repr = {0};
    tt_text *was = tt_capture(&repr);
    tt_repr_exception(caught);
    tt_capture(was);
    tt_str shown = tt_text_str(&repr), ctx = tt_model_caught(&shown, &caught->text, 0);
    tt_text_put(out, ctx.ptr, (size_t)ctx.len);
    tt_drop_str(&shown);
    tt_drop_str(&ctx);
#else
    (void)caught;
    tt_json_puts(out, "{\"error\":{}}");
#endif
}

static void tt_model_failed(const char *title, tt_str details) {
#if TT_ERROR_DETAILS
    tt_model_hold(0, tt_str_view(title, (int64_t)strlen(title)));
    tt_model_hold(1, details);
#else
    (void)title;
    (void)details;
#endif
}

static bool tt_model_reject(tt_errors *e, const char *type, const char *prefix, const tt_loc *loc, tt_json *node) {
    tt_unwinding = false;
    tt_exception caught = tt_take();
    tt_settle_text(&caught);
    tt_text msg = {0}, ctx = {0};
    tt_json_puts(&msg, prefix);
    tt_text_put(&msg, caught.text.ptr, (size_t)caught.text.len);
    if (e->json_mode) tt_model_put_caught(&ctx, &caught);
    else tt_json_puts(&ctx, "{\"error\":{}}");
    tt_errors_add(e, type, loc, tt_str_view(msg.ptr, (int64_t)msg.len), node, tt_str_view(ctx.ptr, (int64_t)ctx.len));
    tt_free(msg.ptr);
    tt_free(ctx.ptr);
    tt_drop_exception(&caught);
    return false;
}

static void tt_model_newline(tt_text *out, int64_t spaces) {
    tt_text_put(out, "\n", 1);
    for (int64_t i = 0; i < spaces; i++) tt_text_put(out, " ", 1);
}

static int64_t tt_model_string_end(const tt_text *in, int64_t i) {
    for (i++; in->ptr[i] != '"'; i++) i += in->ptr[i] == '\\';
    return i + 1;
}

static tt_str tt_model_shown(tt_text *compact, int64_t indent) {
    if (indent < 0) return tt_text_str(compact);
    tt_text out = {0};
    int64_t depth = 0, n = (int64_t)compact->len;
    for (int64_t i = 0; i < n; i++) {
        char c = compact->ptr[i];
        bool opens = c == '{' || c == '[', closes = c == '}' || c == ']';
        if (c == '"') {
            int64_t end = tt_model_string_end(compact, i);
            tt_text_put(&out, compact->ptr + i, (size_t)(end - i));
            i = end - 1;
            continue;
        }
        if (opens && (compact->ptr[i + 1] == '}' || compact->ptr[i + 1] == ']')) {
            tt_text_put(&out, compact->ptr + i++, 2);
            continue;
        }
        if (closes) tt_model_newline(&out, --depth * indent);
        tt_text_put(&out, &c, 1);
        if (opens) depth++;
        if (opens || c == ',') tt_model_newline(&out, depth * indent);
        if (c == ':') tt_text_put(&out, " ", 1);
    }
    tt_free(compact->ptr);
    return tt_text_str(&out);
}

enum { TT_AS_PLAIN, TT_AS_ERRORS, TT_AS_TUPLE, TT_AS_ERROR };

static int tt_model_mode(int parent, bool loc) {
    if (parent == TT_AS_ERRORS) return TT_AS_ERROR;
    return parent == TT_AS_ERROR && loc ? TT_AS_TUPLE : TT_AS_PLAIN;
}

static void tt_model_repr_float(tt_text *out, double v) {
    char buf[64];
    tt_format_float(buf, sizeof buf, v);
    tt_json_puts(out, buf);
}

static void tt_model_repr_as(tt_text *out, const tt_json *n, int mode) {
    if (n->kind == TT_JSON_NULL) tt_json_puts(out, "None");
    else if (n->kind == TT_JSON_BOOL) tt_json_puts(out, n->b ? "True" : "False");
    else if (n->kind == TT_JSON_FLOAT) tt_model_repr_float(out, n->f);
    else if (n->kind == TT_JSON_STR) {
        tt_str text = tt_str_view(n->ptr, n->len);
        tt_text *was = tt_capture(out);
        tt_repr_str(&text);
        tt_capture(was);
    } else if (n->kind == TT_JSON_LIST || n->kind == TT_JSON_OBJECT) {
        bool list = n->kind == TT_JSON_LIST, tuple = list && mode == TT_AS_TUPLE;
        tt_text_put(out, list ? (tuple ? "(" : "[") : "{", 1);
        for (int64_t i = 0; i < n->len; i++) {
            bool loc = !list && n->names[i].len == 3 && memcmp(n->names[i].ptr, "loc", 3) == 0;
            if (i) tt_text_put(out, ", ", 2);
            if (!list) tt_model_repr_as(out, &n->names[i], TT_AS_PLAIN);
            if (!list) tt_text_put(out, ": ", 2);
            tt_model_repr_as(out, &n->items[i], tt_model_mode(mode, loc));
        }
        if (tuple && n->len == 1) tt_text_put(out, ",", 1);
        tt_text_put(out, list ? (tuple ? ")" : "]") : "}", 1);
    } else if (n->kind == TT_JSON_KEPT) {
        tt_text_put(out, n->items[0].ptr, (size_t)n->items[0].len);
    } else {
        tt_json_put_node(out, n, true);
    }
}

static void tt_model_repr(tt_text *out, const tt_json *n) { tt_model_repr_as(out, n, TT_AS_PLAIN); }

static void tt_model_put(tt_text *out, const tt_json *text) { tt_text_put(out, text->ptr, (size_t)text->len); }

static const char *tt_model_kind(const tt_json *n) {
    static const char *const names[] = {"NoneType", "bool", "int", "float", "str", "list", "dict", "UUID", "object"};
    return names[n->kind];
}

static bool tt_model_custom(const tt_json *error) {
    const tt_json *type = tt_json_get(error, "type", 4), *ctx = tt_json_get(error, "ctx", 3);
    return type->len == 11 && memcmp(type->ptr, "value_error", 11) == 0 && !(ctx && tt_json_get(ctx, "error", 5));
}

static void tt_model_error(tt_text *out, const tt_json *error) {
    const tt_json *loc = tt_json_get(error, "loc", 3), *input = tt_json_get(error, "input", 5);
    const tt_json *type = tt_json_get(error, "type", 4), *msg = tt_json_get(error, "msg", 3);
    for (int64_t i = 0; i < loc->len; i++) {
        tt_text_put(out, i ? "." : "\n", 1);
        if (loc->items[i].kind == TT_JSON_STR) tt_text_put(out, loc->items[i].ptr, (size_t)loc->items[i].len);
        else tt_json_put_node(out, &loc->items[i], true);
    }
    tt_json_puts(out, "\n  ");
    tt_model_put(out, msg);
    tt_json_puts(out, " [type=");
    tt_model_put(out, type);
    tt_json_puts(out, ", input_value=");
    tt_text value = {0};
    tt_model_repr(&value, input);
    tt_str shown = tt_text_str(&value);
    if (shown.len <= 50) {
        tt_text_put(out, shown.ptr, (size_t)shown.len);
    } else {
        int64_t head = 25, tail = shown.len - 24;
        while (((unsigned char)shown.ptr[head] & 0xC0) == 0x80) head--;
        while (tail < shown.len && ((unsigned char)shown.ptr[tail] & 0xC0) == 0x80) tail++;
        tt_text_put(out, shown.ptr, (size_t)head);
        tt_json_puts(out, "...");
        tt_text_put(out, shown.ptr + tail, (size_t)(shown.len - tail));
    }
    tt_drop_str(&shown);
    tt_json_puts(out, ", input_type=");
    tt_json_puts(out, tt_model_kind(input));
    tt_json_puts(out, "]");
    if (tt_model_custom(error)) return;
    tt_json_puts(out, "\n    For further information visit https://errors.pydantic.dev/" TT_PYDANTIC "/v/");
    tt_model_put(out, type);
}

static tt_text tt_model_listed(const tt_errors *e, tt_json_doc *doc) {
    tt_text listed = {0};
    tt_json_puts(&listed, "[");
    tt_text_put(&listed, e->data.ptr, e->data.len);
    tt_json_puts(&listed, "]");
    tt_str text = tt_str_view(listed.ptr, (int64_t)listed.len);
    if (!tt_json_parse_held(&text, doc)) doc->root = NULL;
    return listed;
}

static void tt_model_fail(tt_errors *e, const char *title, int line) {
    tt_json_doc doc = {0};
    tt_text listed = tt_model_listed(e, &doc), out = {0};
    tt_json_put_int(&out, e->count);
    tt_json_puts(&out, e->count == 1 ? " validation error for " : " validation errors for ");
    tt_json_puts(&out, title);
    for (int64_t i = 0; doc.root && i < doc.root->len; i++) tt_model_error(&out, &doc.root->items[i]);
    tt_raise_str(TT_VALUE_ERROR, tt_str_view(out.ptr, (int64_t)out.len), line);
    tt_model_failed(title, tt_str_view(listed.ptr, (int64_t)listed.len));
    tt_free(out.ptr);
    tt_free(listed.ptr);
    tt_json_free(&doc);
}

static tt_json *tt_jv(tt_str *json, tt_json_doc *doc, int line) {
    static tt_json none;
    if (tt_json_parse_held(json, doc)) return doc->root;
    tt_raise(TT_RECURSION_ERROR, "maximum recursion depth exceeded", line);
    return &none;
}

static tt_text tt_model_noted;

static void tt_model_note(tt_errors *e) {
    tt_json_doc doc = {0};
    tt_text listed = tt_model_listed(e, &doc);
    for (int64_t i = 0; doc.root && i < doc.root->len; i++) {
        tt_text line = {0};
        tt_model_error(&line, &doc.root->items[i]);
        if (tt_model_noted.len) tt_json_puts(&tt_model_noted, "\x1d\x1e");
#if TT_ERROR_DETAILS
        tt_json_put_node(&tt_model_noted, &doc.root->items[i], true);
        tt_json_puts(&tt_model_noted, "\n");
#endif
        tt_text_put(&tt_model_noted, line.ptr + 1, line.len - 1);
        tt_free(line.ptr);
    }
    tt_free(listed.ptr);
    tt_json_free(&doc);
}

static tt_str tt_model_notes(int line) {
    (void)line;
    tt_text held = tt_model_noted;
    tt_model_noted = (tt_text){0};
    return held.len ? tt_text_str(&held) : tt_no_str();
}

static tt_str tt_model_input_kind(tt_str *json, int line) {
    tt_json_doc doc = {0};
    const char *kind = tt_model_kind(tt_jv(json, &doc, line));
    tt_json_free(&doc);
    return tt_str_new(kind, (int64_t)strlen(kind));
}

static tt_str tt_jv_made(tt_text *out) {
    if (!tt_unwinding) return tt_text_str(out);
    tt_free(out->ptr);
    return tt_no_str();
}

static void tt_jv_raise(tt_error error, const char *format, const char *name, int line) {
    char msg[200];
    snprintf(msg, sizeof msg, format, name);
    tt_raise(error, msg, line);
}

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
    if (a->kind != b->kind) return false;
    if (a->kind == TT_JSON_NULL) return true;
    if (a->kind == TT_JSON_STR) return tt_json_same_text(a, b);
    if (a->len != b->len) return false;
    for (int64_t i = 0; i < a->len; i++) {
        const tt_json *other = a->kind == TT_JSON_LIST ? &b->items[i] : tt_json_get(b, a->names[i].ptr, a->names[i].len);
        if (!other || !tt_jv_same(&a->items[i], other)) return false;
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
    if (a->kind == TT_JSON_LIST && b->kind == TT_JSON_LIST) {
        int64_t n = tt_jv_shorter(a, b);
        for (int64_t i = 0; i < n; i++)
            if (!tt_jv_same(&a->items[i], &b->items[i])) return tt_jv_less(&a->items[i], &b->items[i], line);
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

static void tt_jv_kept(int line) {
    tt_raise(TT_TYPE_ERROR, "this value of a validation error is an object of the program, and typethon keeps only its `repr`", line);
}

static bool tt_jv_opaque(const tt_json *n, int line) {
    bool opaque = n->kind == TT_JSON_KEPT && n->len < 2;
    if (opaque) tt_jv_kept(line);
    return opaque;
}

static const tt_json *tt_jv_find_kept(const tt_json *n) {
    if (n->kind == TT_JSON_KEPT) return n;
    const tt_json *found = NULL;
    bool nested = n->kind == TT_JSON_LIST || n->kind == TT_JSON_OBJECT;
    for (int64_t i = 0; nested && !found && i < n->len; i++) found = tt_jv_find_kept(&n->items[i]);
    return found;
}

static tt_str tt_web_plain(tt_str *json, int line) {
    tt_json_doc doc = {0};
    tt_text out = {0};
    tt_json *n = tt_jv(json, &doc, line);
    if (n->kind == TT_JSON_STR) tt_text_put(&out, n->ptr, (size_t)n->len);
    else if (n->kind != TT_JSON_KEPT) tt_model_repr(&out, n);
    else if (!tt_jv_opaque(n, line)) tt_text_put(&out, n->items[1].ptr, (size_t)n->items[1].len);
    tt_json_free(&doc);
    return tt_jv_made(&out);
}

static tt_str tt_web_repr(tt_str *json, int line) {
    tt_json_doc doc = {0};
    tt_text out = {0};
    tt_model_repr(&out, tt_jv(json, &doc, line));
    tt_json_free(&doc);
    return tt_jv_made(&out);
}

static tt_str tt_web_tupled(tt_str *json, int64_t mode, int line) {
    tt_json_doc doc = {0};
    tt_text out = {0};
    tt_model_repr_as(&out, tt_jv(json, &doc, line), (int)mode);
    tt_json_free(&doc);
    return tt_jv_made(&out);
}

static int64_t tt_web_size(tt_str *json, int line) {
    tt_json_doc doc = {0};
    tt_json *n = tt_jv(json, &doc, line);
    int64_t count = 0;
    if (n->kind == TT_JSON_STR) count = tt_count_chars(n->ptr, n->len);
    else if (n->kind == TT_JSON_LIST || n->kind == TT_JSON_OBJECT) count = n->len;
    else tt_jv_raise(TT_TYPE_ERROR, "object of type '%s' has no len()", tt_model_kind(n), line);
    tt_json_free(&doc);
    return count;
}

static bool tt_web_truthy(tt_str *json, int line) {
    tt_json_doc doc = {0};
    tt_json *n = tt_jv(json, &doc, line);
    tt_jv_opaque(n, line);
    bool truth = tt_jv_truth(n);
    tt_json_free(&doc);
    return truth;
}

static bool tt_web_alike(tt_str *a, tt_str *b, int line) {
    tt_json_doc da = {0}, db = {0};
    bool same = tt_jv_same(tt_jv(a, &da, line), tt_jv(b, &db, line));
    tt_json_free(&da);
    tt_json_free(&db);
    return same;
}

static bool tt_web_less(tt_str *a, tt_str *b, int line) {
    tt_json_doc da = {0}, db = {0};
    bool less = tt_jv_less(tt_jv(a, &da, line), tt_jv(b, &db, line), line);
    tt_json_free(&da);
    tt_json_free(&db);
    return less;
}

static const tt_json *tt_jv_element(const tt_json *n, const tt_json *k, int64_t *at, int line) {
    char msg[120];
    if (n->kind == TT_JSON_OBJECT) {
        const tt_json *found = k->kind == TT_JSON_STR ? tt_json_get(n, k->ptr, k->len) : NULL;
        if (!found) tt_jv_key_error(k, line);
        return found;
    }
    if (n->kind != TT_JSON_LIST && n->kind != TT_JSON_STR) {
        snprintf(msg, sizeof msg, "'%s' object is not subscriptable", tt_model_kind(n));
        tt_raise(TT_TYPE_ERROR, msg, line);
        return NULL;
    }
    const char *what = n->kind == TT_JSON_LIST ? "list" : "string";
    if (k->kind != TT_JSON_INT && k->kind != TT_JSON_BOOL) {
        snprintf(msg, sizeof msg, "%s indices must be integers or slices, not %s", what, tt_model_kind(k));
        tt_raise(TT_TYPE_ERROR, msg, line);
        return NULL;
    }
    int64_t count = n->kind == TT_JSON_LIST ? n->len : tt_count_chars(n->ptr, n->len);
    int64_t i = k->big ? INT64_MAX : tt_jv_int(k);
    i += i < 0 ? count : 0;
    if (i < 0 || i >= count) {
        snprintf(msg, sizeof msg, "%s index out of range", what);
        tt_raise(TT_INDEX_ERROR, msg, line);
        return NULL;
    }
    *at = i;
    return n->kind == TT_JSON_LIST ? &n->items[i] : NULL;
}

static tt_str tt_web_item(tt_str *json, tt_str *key, int line) {
    tt_json_doc doc = {0}, kd = {0};
    tt_text out = {0};
    int64_t at = 0;
    tt_json *n = tt_jv(json, &doc, line);
    tt_json *k = tt_jv(key, &kd, line);
    const tt_json *found = tt_jv_element(n, k, &at, line);
    if (found) {
        tt_json_put_node(&out, found, true);
    } else if (!tt_unwinding) {
        tt_str whole = tt_str_view(n->ptr, n->len), one = tt_str_slice(&whole, at, at + 1);
        tt_json_put_str(&out, one.ptr, one.len);
        tt_drop_str(&one);
    }
    tt_json_free(&doc);
    tt_json_free(&kd);
    return tt_jv_made(&out);
}

static bool tt_web_has(tt_str *json, tt_str *key, int line) {
    tt_json_doc doc = {0}, kd = {0};
    tt_json *n = tt_jv(json, &doc, line);
    tt_json *k = tt_jv(key, &kd, line);
    bool found = false;
    if (n->kind == TT_JSON_OBJECT) {
        found = k->kind == TT_JSON_STR && tt_json_get(n, k->ptr, k->len) != NULL;
    } else if (n->kind == TT_JSON_LIST) {
        for (int64_t i = 0; !found && i < n->len; i++) found = tt_jv_same(&n->items[i], k);
    } else if (n->kind == TT_JSON_STR && k->kind == TT_JSON_STR) {
        for (int64_t i = 0; !found && i + k->len <= n->len; i++)
            found = k->len == 0 || memcmp(n->ptr + i, k->ptr, (size_t)k->len) == 0;
    } else if (n->kind == TT_JSON_STR) {
        tt_jv_raise(TT_TYPE_ERROR, "'in <string>' requires string as left operand, not %s", tt_model_kind(k), line);
    } else {
        tt_jv_raise(TT_TYPE_ERROR, "argument of type '%s' is not iterable", tt_model_kind(n), line);
    }
    tt_json_free(&doc);
    tt_json_free(&kd);
    return found;
}

static tt_str tt_web_get(tt_str *json, tt_str *key, tt_str *fallback, int line) {
    tt_json_doc doc = {0};
    tt_text out = {0};
    tt_json *n = tt_jv(json, &doc, line);
    if (n->kind != TT_JSON_OBJECT) {
        tt_jv_raise(TT_TYPE_ERROR, "'%s' object has no attribute 'get'", tt_model_kind(n), line);
    } else {
        const tt_json *found = tt_json_get(n, key->ptr, key->len);
        if (found) tt_json_put_node(&out, found, true);
        else tt_text_put(&out, fallback->ptr, (size_t)fallback->len);
    }
    tt_json_free(&doc);
    return tt_jv_made(&out);
}

static tt_str tt_web_key(tt_str *json, int64_t i, int line) {
    tt_json_doc doc = {0};
    tt_json *n = tt_jv(json, &doc, line);
    tt_str key = tt_no_str();
    if (n->kind == TT_JSON_OBJECT) key = tt_str_new(n->names[i].ptr, n->names[i].len);
    else tt_jv_raise(TT_TYPE_ERROR, "'%s' object has no attribute 'keys'", tt_model_kind(n), line);
    tt_json_free(&doc);
    return key;
}

static tt_str tt_web_value(tt_str *json, int64_t i, int line) {
    tt_json_doc doc = {0};
    tt_text out = {0};
    tt_json *n = tt_jv(json, &doc, line);
    if (n->kind == TT_JSON_OBJECT) tt_json_put_node(&out, &n->items[i], true);
    else tt_jv_raise(TT_TYPE_ERROR, "'%s' object has no attribute 'values'", tt_model_kind(n), line);
    tt_json_free(&doc);
    return tt_jv_made(&out);
}

static tt_str tt_web_joined(tt_str *a, tt_str *b, tt_str *name, int line) {
    tt_json_doc da = {0}, db = {0};
    tt_text out = {0};
    const tt_json *x = tt_jv(a, &da, line), *y = tt_jv(b, &db, line);
    const tt_json *bad = x->kind != TT_JSON_OBJECT ? x : y->kind != TT_JSON_OBJECT ? y : NULL;
    int64_t clash = -1;
    for (int64_t i = 0; !bad && clash < 0 && i < y->len; i++)
        if (tt_json_get(x, y->names[i].ptr, y->names[i].len)) clash = i;
    if (bad || clash >= 0) {
        tt_text msg = {0};
        tt_json_puts(&msg, "__main__.");
        tt_text_put(&msg, name->ptr, (size_t)name->len);
        tt_json_puts(&msg, bad ? "() argument after ** must be a mapping, not " : "() got multiple values for keyword argument '");
        if (bad) tt_json_puts(&msg, tt_model_kind(bad));
        else tt_model_put(&msg, &y->names[clash]);
        if (!bad) tt_json_puts(&msg, "'");
        tt_raise_str(TT_TYPE_ERROR, tt_str_view(msg.ptr, (int64_t)msg.len), line);
        tt_free(msg.ptr);
    } else {
        tt_text_put(&out, "{", 1);
        for (int64_t i = 0; i < x->len + y->len; i++) {
            const tt_json *side = i < x->len ? x : y;
            int64_t at = i < x->len ? i : i - x->len;
            if (i) tt_text_put(&out, ",", 1);
            tt_json_put_str(&out, side->names[at].ptr, side->names[at].len);
            tt_text_put(&out, ":", 1);
            tt_json_put_node(&out, &side->items[at], true);
        }
        tt_text_put(&out, "}", 1);
    }
    tt_json_free(&da);
    tt_json_free(&db);
    return tt_jv_made(&out);
}

static void tt_jv_pair(tt_text *out, bool *first, const tt_json *name, const tt_json *value) {
    if (!*first) tt_text_put(out, ",", 1);
    *first = false;
    tt_json_put_str(out, name->ptr, name->len);
    tt_text_put(out, ":", 1);
    tt_json_put_node(out, value, true);
}

static void tt_jv_put_object(tt_text *out, const tt_json *n, const tt_json *name, const tt_json *with) {
    bool first = true, found = false;
    tt_text_put(out, "{", 1);
    for (int64_t i = 0; i < n->len; i++) {
        bool same = tt_json_same_text(&n->names[i], name);
        found = found || same;
        if (same && !with) continue;
        tt_jv_pair(out, &first, &n->names[i], same ? with : &n->items[i]);
    }
    if (!found && with) tt_jv_pair(out, &first, name, with);
    tt_text_put(out, "}", 1);
}

static void tt_jv_put_list(tt_text *out, const tt_json *n, int64_t at, const tt_json *with, bool more) {
    bool first = true;
    tt_text_put(out, "[", 1);
    for (int64_t i = 0; i < n->len; i++) {
        if (i == at && !with) continue;
        if (!first) tt_text_put(out, ",", 1);
        first = false;
        tt_json_put_node(out, i == at ? with : &n->items[i], true);
    }
    if (more) {
        if (!first) tt_text_put(out, ",", 1);
        tt_json_put_node(out, with, true);
    }
    tt_text_put(out, "]", 1);
}

static void tt_jv_put_update(tt_text *out, const tt_json *x, const tt_json *y) {
    bool first = true;
    tt_text_put(out, "{", 1);
    for (int64_t i = 0; i < x->len; i++) {
        const tt_json *over = tt_json_get(y, x->names[i].ptr, x->names[i].len);
        tt_jv_pair(out, &first, &x->names[i], over ? over : &x->items[i]);
    }
    for (int64_t i = 0; i < y->len; i++)
        if (!tt_json_get(x, y->names[i].ptr, y->names[i].len)) tt_jv_pair(out, &first, &y->names[i], &y->items[i]);
    tt_text_put(out, "}", 1);
}

static int64_t tt_jv_slot(const tt_json *n, const tt_json *k, int line) {
    char msg[120];
    if (!tt_jv_numeric(k) || k->kind == TT_JSON_FLOAT) {
        snprintf(msg, sizeof msg, "list indices must be integers or slices, not %s", tt_model_kind(k));
        tt_raise(TT_TYPE_ERROR, msg, line);
        return -1;
    }
    int64_t i = tt_jv_int(k);
    if (k->big) i = INT64_MAX;
    i += i < 0 ? n->len : 0;
    if (i < 0 || i >= n->len) {
        tt_raise(TT_INDEX_ERROR, "list assignment index out of range", line);
        return -1;
    }
    return i;
}

static void tt_jv_edit_item(tt_text *out, const tt_json *n, const tt_json *k, const tt_json *v, bool set, int line) {
    if (n->kind == TT_JSON_OBJECT) {
        bool named = k->kind == TT_JSON_STR && tt_json_get(n, k->ptr, k->len) != NULL;
        if (!set && !named) tt_jv_key_error(k, line);
        else if (k->kind != TT_JSON_STR) tt_jv_raise(TT_TYPE_ERROR, "an Any object has str keys, not %s", tt_model_kind(k), line);
        else tt_jv_put_object(out, n, k, set ? v : NULL);
    } else if (n->kind == TT_JSON_LIST) {
        int64_t at = tt_jv_slot(n, k, line);
        if (at >= 0) tt_jv_put_list(out, n, at, set ? v : NULL, false);
    } else if (set) {
        tt_jv_raise(TT_TYPE_ERROR, "'%s' object does not support item assignment", tt_model_kind(n), line);
    } else {
        tt_jv_raise(TT_TYPE_ERROR, "'%s' object doesn't support item deletion", tt_model_kind(n), line);
    }
}

static tt_str tt_web_edit(tt_str *json, tt_str *key, tt_str *value, int64_t how, int line) {
    tt_json_doc dn = {0}, dk = {0}, dv = {0};
    tt_text out = {0};
    const tt_json *n = tt_jv(json, &dn, line), *k = tt_jv(key, &dk, line), *v = tt_jv(value, &dv, line);
    bool object = n->kind == TT_JSON_OBJECT;
    if (how <= 1) tt_jv_edit_item(&out, n, k, v, how == 0, line);
    else if (how == 2 && object && v->kind == TT_JSON_OBJECT) tt_jv_put_update(&out, n, v);
    else if (how == 2 && object) tt_jv_raise(TT_TYPE_ERROR, "update() takes an object here, not %s", tt_model_kind(v), line);
    else if (how == 3 && n->kind == TT_JSON_LIST) tt_jv_put_list(&out, n, -1, v, true);
    else if (how == 2) tt_jv_raise(TT_ATTRIBUTE_ERROR, "'%s' object has no attribute 'update'", tt_model_kind(n), line);
    else tt_jv_raise(TT_ATTRIBUTE_ERROR, "'%s' object has no attribute 'append'", tt_model_kind(n), line);
    tt_json_free(&dn);
    tt_json_free(&dk);
    tt_json_free(&dv);
    return tt_jv_made(&out);
}

static void tt_jv_escape(tt_text *o, uint32_t cp) {
    char esc[16];
    snprintf(esc, sizeof esc, "\\u%04x", (unsigned)cp);
    tt_json_puts(o, esc);
}

static void tt_jv_ascii(tt_text *o, const char *p, int64_t n) {
    char esc[16];
    tt_text_put(o, "\"", 1);
    for (int64_t i = 0; i < n;) {
        unsigned char c = (unsigned char)p[i];
        int64_t k = c < 0x80 ? 1 : (int64_t)tt_json_utf8_length((const unsigned char *)p + i, n - i);
        k = k ? k : 1;
        if (c < 0x80) {
            const char *named = tt_json_named(c);
            if (named) tt_json_puts(o, named);
            else if (c < 0x20 || c == 0x7f) tt_jv_escape(o, c);
            else tt_text_put(o, p + i, 1);
            i += k;
            continue;
        }
        uint32_t cp = k == 2 ? c & 0x1fu : k == 3 ? c & 0x0fu : c & 0x07u;
        for (int64_t j = 1; j < k; j++) cp = cp << 6 | ((unsigned char)p[i + j] & 0x3fu);
        if (cp >= 0x10000) {
            cp -= 0x10000;
            snprintf(esc, sizeof esc, "\\u%04x\\u%04x", (unsigned)(0xd800 + (cp >> 10)), (unsigned)(0xdc00 + (cp & 0x3ff)));
            tt_json_puts(o, esc);
        } else {
            tt_jv_escape(o, cp);
        }
        i += k;
    }
    tt_text_put(o, "\"", 1);
}

static void tt_jv_newline(tt_text *o, int64_t indent, int64_t depth) {
    tt_text_put(o, "\n", 1);
    for (int64_t i = 0; i < indent * depth; i++) tt_text_put(o, " ", 1);
}

static int64_t *tt_jv_order(const tt_json *n) {
    int64_t *order = tt_alloc((size_t)tt_size(0, n->len, (int64_t)sizeof(int64_t)));
    for (int64_t i = 0; i < n->len; i++) {
        int64_t at = i;
        while (at > 0 && tt_jv_before(&n->names[i], &n->names[order[at - 1]])) {
            order[at] = order[at - 1];
            at--;
        }
        order[at] = i;
    }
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
    int64_t *order = sort && !list ? tt_jv_order(n) : NULL;
    tt_json_puts(o, list ? "[" : "{");
    for (int64_t k = 0; k < n->len; k++) {
        int64_t i = order ? order[k] : k;
        if (k) tt_json_puts(o, indent == -1 ? ", " : ",");
        if (indent >= 0) tt_jv_newline(o, indent, depth + 1);
        if (!list && ascii) tt_jv_ascii(o, n->names[i].ptr, n->names[i].len);
        else if (!list) tt_json_put_str(o, n->names[i].ptr, n->names[i].len);
        if (!list) tt_json_puts(o, indent == -2 ? ":" : ": ");
        tt_jv_dump(o, &n->items[i], indent, depth + 1, ascii, sort);
    }
    if (indent >= 0) tt_jv_newline(o, indent, depth);
    tt_json_puts(o, list ? "]" : "}");
    if (order) tt_free(order);
}

static tt_str tt_web_dumps(tt_str *json, int64_t indent, bool ascii, bool sort, int line) {
    tt_json_doc doc = {0};
    tt_text out = {0};
    const tt_json *n = tt_jv(json, &doc, line);
    if (TT_ERROR_DETAILS && tt_jv_find_kept(n)) tt_raise(TT_TYPE_ERROR, "an object of a validation error is not JSON serializable", line);
    else tt_jv_dump(&out, n, indent, 0, ascii, sort);
    tt_json_free(&doc);
    return tt_jv_made(&out);
}

static tt_str tt_web_loads(tt_str *text, int line) {
    tt_json_doc doc = {0};
    tt_text out = {0};
    tt_str result = tt_no_str();
    if (tt_json_parse_python(text, &doc)) {
        tt_json_put_node(&out, doc.root, true);
        result = tt_text_str(&out);
    } else if (doc.code == TT_JE_DEPTH) {
        const char *kind = doc.text[doc.at] == '[' ? "array" : "object";
        tt_jv_raise(TT_RECURSION_ERROR, "maximum recursion depth exceeded while decoding a JSON %s from a unicode string", kind, line);
    } else {
        int64_t row, column;
        char tail[96];
        tt_json_describe(&doc, &out);
        tt_json_python_place(&doc, &row, &column);
        snprintf(tail, sizeof tail, ": line %lld column %lld (char %lld)", (long long)row, (long long)column, (long long)tt_json_error_chars(&doc));
        tt_json_puts(&out, tail);
        tt_str why = tt_text_str(&out);
        tt_raise_str(TT_VALUE_ERROR, why, line);
        tt_drop_str(&why);
    }
    tt_json_free(&doc);
    return result;
}
