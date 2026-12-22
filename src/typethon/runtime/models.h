static bool tt_model_reject(tt_errors *e, const char *type, const char *prefix, const tt_loc *loc, tt_json *node) {
    tt_unwinding = false;
    tt_exception caught = tt_take();
    tt_text msg = {0}, ctx = {0};
    tt_json_puts(&msg, prefix);
    tt_text_put(&msg, caught.text.ptr, (size_t)caught.text.len);
    tt_json_puts(&ctx, "{\"error\":{}}");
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

static void tt_model_repr(tt_text *out, const tt_json *n) {
    if (n->kind == TT_JSON_NULL) tt_json_puts(out, "None");
    else if (n->kind == TT_JSON_BOOL) tt_json_puts(out, n->b ? "True" : "False");
    else if (n->kind == TT_JSON_STR) {
        tt_str text = tt_str_view(n->ptr, n->len);
        tt_text *was = tt_capture(out);
        tt_repr_str(&text);
        tt_capture(was);
    } else if (n->kind == TT_JSON_LIST || n->kind == TT_JSON_OBJECT) {
        bool list = n->kind == TT_JSON_LIST;
        tt_text_put(out, list ? "[" : "{", 1);
        for (int64_t i = 0; i < n->len; i++) {
            if (i) tt_text_put(out, ", ", 2);
            if (!list) tt_model_repr(out, &n->names[i]);
            if (!list) tt_text_put(out, ": ", 2);
            tt_model_repr(out, &n->items[i]);
        }
        tt_text_put(out, list ? "]" : "}", 1);
    } else {
        tt_json_put_node(out, n, true);
    }
}

static void tt_model_put(tt_text *out, const tt_json *text) { tt_text_put(out, text->ptr, (size_t)text->len); }

static const char *tt_model_kind(const tt_json *n) {
    static const char *const names[] = {"NoneType", "bool", "int", "float", "str", "list", "dict"};
    return names[n->kind];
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
    if (shown.chars <= 50) {
        tt_text_put(out, shown.ptr, (size_t)shown.len);
    } else {
        tt_str head = tt_str_slice(&shown, 0, 25), tail = tt_str_slice(&shown, shown.chars - 24, shown.chars);
        tt_text_put(out, head.ptr, (size_t)head.len);
        tt_json_puts(out, "...");
        tt_text_put(out, tail.ptr, (size_t)tail.len);
        tt_drop_str(&head);
        tt_drop_str(&tail);
    }
    tt_drop_str(&shown);
    tt_json_puts(out, ", input_type=");
    tt_json_puts(out, tt_model_kind(input));
    tt_json_puts(out, "]\n    For further information visit https://errors.pydantic.dev/" TT_PYDANTIC "/v/");
    tt_model_put(out, type);
}

static void tt_model_fail(tt_errors *e, const char *title, int line) {
    tt_text listed = {0}, out = {0};
    tt_json_puts(&listed, "[");
    tt_text_put(&listed, e->data.ptr, e->data.len);
    tt_json_puts(&listed, "]");
    tt_str text = tt_str_view(listed.ptr, (int64_t)listed.len);
    tt_json_doc doc = {0};
    tt_json_parse(&text, &doc);
    tt_json_put_int(&out, e->count);
    tt_json_puts(&out, e->count == 1 ? " validation error for " : " validation errors for ");
    tt_json_puts(&out, title);
    for (int64_t i = 0; i < doc.root->len; i++) tt_model_error(&out, &doc.root->items[i]);
    tt_raise_str(TT_VALUE_ERROR, tt_str_view(out.ptr, (int64_t)out.len), line);
    tt_free(out.ptr);
    tt_free(listed.ptr);
    tt_json_free(&doc);
}
