static TT_THREAD struct {
    char *ptr;
    int64_t len;
} tt_model_failure[2];

static void tt_model_hold(int which, tt_str text) {
    char *copy = realloc(tt_model_failure[which].ptr, (size_t)tt_size(1, text.len, 1));
    if (!copy) tt_out_of_memory();
    if (text.len) memcpy(copy, text.ptr, (size_t)text.len);
    tt_model_failure[which].ptr = copy;
    tt_model_failure[which].len = text.len;
}

static tt_str tt_model_failed_title(int line) {
    (void)line;
    return tt_str_new(tt_model_failure[0].ptr, tt_model_failure[0].len);
}

static tt_str tt_model_failed_details(int line) {
    (void)line;
    return tt_str_new(tt_model_failure[1].ptr, tt_model_failure[1].len);
}

static void tt_model_put_kept(tt_text *out, tt_str *shown, tt_str *text) {
    tt_json_puts(out, "@[");
    tt_json_put_str(out, shown->ptr, shown->len);
    if (text) {
        tt_json_puts(out, ",");
        tt_json_put_str(out, text->ptr, text->len);
    }
    tt_json_puts(out, "]");
}

static tt_str tt_model_caught(tt_str *shown, tt_str *text, int line) {
    (void)line;
    tt_text out = {0};
    tt_json_puts(&out, "{\"error\":");
    tt_model_put_kept(&out, shown, text);
    tt_json_puts(&out, "}");
    return tt_text_str(&out);
}

static tt_str tt_model_reason(tt_str *why, int line) {
    (void)line;
    tt_text out = {0};
    tt_json_puts(&out, "{\"reason\":");
    tt_json_put_text(&out, why);
    tt_json_puts(&out, "}");
    return tt_text_str(&out);
}

typedef struct {
    const char *p;
    int64_t n, i;
} tt_repr_scan;

static bool tt_literal_word(tt_repr_scan *l, const char *word) {
    int64_t k = (int64_t)strlen(word);
    if (l->n - l->i < k || memcmp(l->p + l->i, word, (size_t)k) != 0) return false;
    l->i += k;
    return true;
}

static int tt_literal_code(tt_repr_scan *l, int digits, char *buf) {
    uint32_t cp = 0;
    for (int k = 0; k < digits; k++, l->i++) {
        int digit = l->i < l->n ? tt_hex_digit((unsigned char)l->p[l->i]) : -1;
        if (digit < 0) return 0;
        cp = cp << 4 | (uint32_t)digit;
    }
    return tt_json_utf8_put(buf, cp);
}

static bool tt_literal_escape(tt_repr_scan *l, tt_text *plain) {
    char c = l->i < l->n ? l->p[l->i++] : 0, buf[8];
    int digits = c == 'x' ? 2 : c == 'u' ? 4 : c == 'U' ? 8 : 0, width = 1;
    buf[0] = tt_json_escaped(c, "nrt\\'\"", "\n\r\t\\'\"");
    if (!buf[0]) width = digits ? tt_literal_code(l, digits, buf) : 0;
    tt_text_put(plain, buf, (size_t)width);
    return width > 0;
}

static bool tt_literal_text(tt_repr_scan *l, tt_text *out) {
    char quote = l->p[l->i++];
    tt_text plain = {0};
    bool ok = true;
    while (ok && l->i < l->n && l->p[l->i] != quote) {
        if (tt_literal_word(l, "\\")) ok = tt_literal_escape(l, &plain);
        else tt_text_put(&plain, &l->p[l->i++], 1);
    }
    ok = ok && l->i++ < l->n;
    if (ok) tt_json_put_str(out, plain.ptr ? plain.ptr : "", (int64_t)plain.len);
    tt_free(plain.ptr);
    return ok;
}

static bool tt_literal_number(tt_repr_scan *l, tt_text *out) {
    int64_t from = l->i;
    while (l->i < l->n && (tt_json_digit(l->p, l->i, l->n) || memchr("+-.e", l->p[l->i], 4))) l->i++;
    if (l->i == from || !tt_json_digit(l->p, l->i - 1, l->n)) return false;
    tt_text_put(out, l->p + from, (size_t)(l->i - from));
    return true;
}

static bool tt_literal_value(tt_repr_scan *l, tt_text *out);

static bool tt_literal_key(tt_repr_scan *l, tt_text *out) {
    bool quoted = l->i < l->n && (l->p[l->i] == '\'' || l->p[l->i] == '"');
    if (!quoted || !tt_literal_text(l, out) || !tt_literal_word(l, ": ")) return false;
    tt_json_puts(out, ":");
    return true;
}

static bool tt_literal_items(tt_repr_scan *l, tt_text *out, bool keyed) {
    const char *close = keyed ? "}" : "]";
    l->i++;
    tt_json_puts(out, keyed ? "{" : "[");
    for (bool first = true; !tt_literal_word(l, close); first = false) {
        if (!first && !tt_literal_word(l, ", ")) return false;
        if (!first) tt_json_puts(out, ",");
        if (keyed && !tt_literal_key(l, out)) return false;
        if (!tt_literal_value(l, out)) return false;
    }
    tt_json_puts(out, close);
    return true;
}

static bool tt_literal_value(tt_repr_scan *l, tt_text *out) {
    static const char *const words[][2] = {
        {"None", "null"}, {"True", "true"}, {"False", "false"}, {"nan", "NaN"}, {"inf", "Infinity"}, {"-inf", "-Infinity"}
    };
    for (size_t k = 0; k < sizeof words / sizeof words[0]; k++) {
        if (!tt_literal_word(l, words[k][0])) continue;
        tt_json_puts(out, words[k][1]);
        return true;
    }
    char c = l->i < l->n ? l->p[l->i] : 0;
    if (c == '\'' || c == '"') return tt_literal_text(l, out);
    if (c == '[' || c == '{') return tt_literal_items(l, out, c == '{');
    return tt_literal_number(l, out);
}

static void tt_model_put_input(tt_text *out, tt_str *shown) {
    tt_text read = {0};
    tt_repr_scan l = {shown->ptr, shown->len, 0};
    if (tt_literal_value(&l, &read) && l.i == l.n) tt_text_put(out, read.ptr, read.len);
    else tt_model_put_kept(out, shown, NULL);
    tt_free(read.ptr);
}

static void tt_model_put_loc(tt_text *out, tt_str *loc) {
    tt_json_puts(out, "[");
    for (int64_t i = 0; i < loc->len;) {
        bool index = loc->ptr[i] == '\x01';
        int64_t start = index || loc->ptr[i] == '\x02' ? i + 1 : i, end = start;
        while (end < loc->len && loc->ptr[end] != '\x01' && loc->ptr[end] != '\x02') end++;
        if (i) tt_json_puts(out, ",");
        if (index) tt_text_put(out, loc->ptr + start, (size_t)(end - start));
        else tt_json_put_str(out, loc->ptr + start, end - start);
        i = end;
    }
    tt_json_puts(out, "]");
}

static tt_str tt_model_detail(tt_str *loc, tt_str *message, tt_str *kind, tt_str *shown, tt_str *ctx, int line) {
    (void)line;
    tt_text out = {0};
    tt_json_puts(&out, "{\"type\":");
    tt_json_put_text(&out, kind);
    tt_json_puts(&out, ",\"loc\":");
    tt_model_put_loc(&out, loc);
    tt_json_puts(&out, ",\"msg\":");
    tt_json_put_text(&out, message);
    tt_json_puts(&out, ",\"input\":");
    tt_model_put_input(&out, shown);
    if (ctx->len) tt_json_puts(&out, ",\"ctx\":");
    tt_text_put(&out, ctx->ptr, (size_t)ctx->len);
    tt_json_puts(&out, "}");
    return tt_text_str(&out);
}

static void tt_model_serialize(tt_text *out, const tt_json *n, int line) {
    if (tt_json_typed(n)) {
        tt_json_put_as(out, n, false, false);
    } else if (n->kind == TT_JSON_KEPT && n->len < 2) {
        tt_jv_kept(line);
    } else if (n->kind == TT_JSON_KEPT) {
        tt_json_put_node(out, &n->items[1], false);
    } else if (n->kind == TT_JSON_OBJECT) {
        tt_json_puts(out, "{");
        for (int64_t i = 0; i < n->len; i++) {
            if (i) tt_json_puts(out, ",");
            tt_json_put_name(out, &n->names[i], false, false);
            tt_json_puts(out, ":");
            tt_model_serialize(out, &n->items[i], line);
        }
        tt_json_puts(out, "}");
    } else {
        tt_json_put_node(out, n, false);
    }
}

enum { TT_WITH_URL = 1, TT_WITH_CONTEXT = 2, TT_WITH_INPUT = 4, TT_WITH_JSON = 8 };

static void tt_model_put_place(tt_text *out, const tt_json *place, const tt_text *at) {
    tt_text_put(out, at->ptr, at->len);
    for (int64_t i = 0; i < place->len; i++) {
        if (i || at->len > 1) tt_json_puts(out, ",");
        tt_json_put_node(out, &place->items[i], true);
    }
    tt_json_puts(out, "]");
}

static bool tt_model_held_error(const tt_json *context) {
    const tt_json *error = context->kind == TT_JSON_OBJECT ? tt_json_get(context, "error", 5) : NULL;
    return error && error->kind == TT_JSON_KEPT;
}

static void tt_model_put_error(tt_text *out, const tt_json *error, int64_t parts, const tt_text *at, int line) {
    static const char *const keys[] = {"type", "loc", "msg", "input", "ctx"};
    static const int64_t needs[] = {0, 0, 0, TT_WITH_INPUT, TT_WITH_CONTEXT};
    for (size_t k = 0; k < sizeof keys / sizeof keys[0]; k++) {
        const tt_json *part = tt_json_get(error, keys[k], (int64_t)strlen(keys[k]));
        if (!part || (parts & needs[k]) != needs[k]) continue;
        tt_json_puts(out, k ? "," : "{");
        tt_json_quote(out, keys[k]);
        tt_json_puts(out, ":");
        if (at && k == 1) tt_model_put_place(out, part, at);
        else if (at && k == 4 && (parts & TT_WITH_JSON) && tt_model_held_error(part))
            tt_json_puts(out, "{\"error\":{}}");
        else if (parts & TT_WITH_JSON) tt_model_serialize(out, part, line);
        else tt_json_put_node(out, part, true);
    }
    if ((parts & TT_WITH_URL) && !tt_model_custom(error)) {
        tt_json_puts(out, ",\"url\":\"https://errors.pydantic.dev/" TT_PYDANTIC "/v/");
        tt_model_put(out, tt_json_get(error, "type", 4));
        tt_json_puts(out, "\"");
    }
    tt_json_puts(out, "}");
}

static tt_str tt_model_errors(tt_str *details, int64_t parts, int64_t indent, int line) {
    tt_json_doc doc = {0};
    tt_text out = {0};
    const tt_json *all = tt_jv(details, &doc, line);
    tt_json_puts(&out, "[");
    for (int64_t i = 0; i < all->len; i++) {
        if (i) tt_json_puts(&out, ",");
        tt_model_put_error(&out, &all->items[i], parts, NULL, line);
    }
    tt_json_puts(&out, "]");
    tt_json_free(&doc);
    return tt_unwinding ? tt_jv_made(&out) : tt_model_shown(&out, indent);
}

static void tt_errors_nested(tt_errors *e, const tt_text *at, tt_str *details) {
    tt_json_doc doc = {0};
    const tt_json *inner = tt_jv(details, &doc, 0);
    int64_t parts = TT_WITH_INPUT | TT_WITH_CONTEXT | (e->json_mode ? 0 : TT_WITH_JSON);
    for (int64_t i = 0; i < inner->len; i++) {
        if (e->count++) tt_text_byte(&e->data, ',');
        tt_model_put_error(&e->data, &inner->items[i], parts, at, 0);
    }
    tt_json_free(&doc);
}

static tt_str tt_model_nested(tt_str *loc, tt_str *details, int line) {
    tt_errors found = {0};
    tt_text at = {0};
    found.json_mode = true;
    tt_model_put_loc(&at, loc);
    at.len--;
    tt_errors_nested(&found, &at, details);
    tt_model_note(&found);
    tt_errors_drop(&found);
    tt_free(at.ptr);
    return tt_model_notes(line);
}

static bool tt_model_unfold(tt_errors *e, const tt_loc *loc, tt_str *details) {
    tt_unwinding = false;
    tt_exception caught = tt_take();
    tt_text at = {0};
    tt_json_puts(&at, "[");
    tt_loc_put(&at, loc);
    tt_errors_nested(e, &at, details);
    tt_free(at.ptr);
    tt_drop_exception(&caught);
    return false;
}
