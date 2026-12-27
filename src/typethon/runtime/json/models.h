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
    if (!tt_indent_fits(indent, 0)) {
        tt_free(compact->ptr);
        return tt_no_str();
    }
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

static void tt_model_put(tt_text *out, const tt_json *text) { tt_text_put(out, text->ptr, (size_t)text->len); }

static void tt_model_repr_float(tt_text *out, double v) {
    char buf[64];
    tt_format_float(buf, sizeof buf, v);
    tt_json_puts(out, buf);
}

static void tt_model_repr(tt_text *out, const tt_json *n) {
    if (n->kind == TT_JSON_NULL) tt_json_puts(out, "None");
    else if (n->kind == TT_JSON_BOOL) tt_json_puts(out, n->b ? "True" : "False");
    else if (n->kind == TT_JSON_FLOAT) tt_model_repr_float(out, n->f);
    else if (n->kind == TT_JSON_STR) {
        tt_str text = tt_str_view(n->ptr, n->len);
        tt_text *was = tt_capture(out);
        tt_repr_str(&text);
        tt_capture(was);
    } else if (n->kind == TT_JSON_LIST || n->kind == TT_JSON_OBJECT) {
        bool list = n->kind == TT_JSON_LIST;
        tt_text_put(out, list ? (n->tuple ? "(" : "[") : "{", 1);
        for (int64_t i = 0; i < n->len; i++) {
            tt_json name = tt_json_name(n, i);
            tt_json item = tt_json_at(n, i);
            if (i) tt_text_put(out, ", ", 2);
            if (!list) tt_model_repr(out, &name);
            if (!list) tt_text_put(out, ": ", 2);
            tt_model_repr(out, &item);
        }
        if (n->tuple && n->len == 1) tt_text_put(out, ",", 1);
        tt_text_put(out, list ? (n->tuple ? ")" : "]") : "}", 1);
    } else if (n->kind == TT_JSON_KEPT) {
        tt_json shown = tt_json_at(n, 0);
        tt_model_put(out, &shown);
    } else {
        tt_json_put_node(out, n, true);
    }
}

static const char *tt_model_kind(const tt_json *n) {
    static const char *const names[] = {"NoneType", "bool", "int", "float", "str", "list", "dict", "object", "UUID"};
    return n->tuple ? "tuple" : names[n->kind];
}

static void tt_model_put_kind(tt_text *out, const tt_json *n) {
    if (!tt_json_typed(n)) {
        tt_json_puts(out, tt_model_kind(n));
        return;
    }
    tt_json name = tt_json_class(n);
    tt_model_put(out, &name);
}

static bool tt_model_custom(const tt_json *error) {
    const tt_json *type = tt_json_get(error, "type", 4), *ctx = tt_json_get(error, "ctx", 3);
    return type->len >= 11 && memcmp(type->ptr, "value_error", 11) == 0 && !(ctx && tt_json_get(ctx, "error", 5));
}

static void tt_model_put_step(tt_text *out, const tt_json *step) {
    bool text = step->kind == TT_JSON_STR, dotted = text && step->len && memchr(step->ptr, '.', (size_t)step->len);
    if (dotted) tt_text_byte(out, '`');
    if (text) tt_text_put(out, step->ptr, (size_t)step->len);
    else tt_json_put_node(out, step, true);
    if (dotted) tt_text_byte(out, '`');
}

static void tt_model_error(tt_text *out, const tt_json *error) {
    const tt_json *loc = tt_json_get(error, "loc", 3), *input = tt_json_get(error, "input", 5);
    const tt_json *type = tt_json_get(error, "type", 4), *msg = tt_json_get(error, "msg", 3);
    for (int64_t i = 0; i < loc->len; i++) {
        tt_text_put(out, i ? "." : "\n", 1);
        tt_model_put_step(out, &loc->items[i]);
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
    tt_model_put_kind(out, input);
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

static void tt_json_too_deep(int line) { tt_raise(TT_RECURSION_ERROR, "maximum recursion depth exceeded", line); }

static void tt_jv_kept(int line) {
    tt_raise(TT_TYPE_ERROR, "this value of a validation error is an object of the program, and typethon keeps only its `repr`", line);
}

static tt_json *tt_jv(tt_str *json, tt_json_doc *doc, int line) {
    static tt_json none;
    if (tt_json_parse_held(json, doc)) return doc->root;
    tt_json_too_deep(line);
    return &none;
}

static TT_THREAD tt_text tt_model_noted;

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

static tt_str tt_jv_made(tt_text *out) {
    if (!tt_unwinding) return tt_text_str(out);
    tt_free(out->ptr);
    return tt_no_str();
}
