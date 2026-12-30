static void tt_json_puts(tt_text *o, const char *s) { tt_text_put(o, s, strlen(s)); }

static void tt_json_put_int(tt_text *o, int64_t v) {
    char buf[24];
    tt_str s = tt_int_text(buf, v);
    tt_text_put(o, s.ptr, (size_t)s.len);
}

enum { TT_STYLE_ORJSON = 1, TT_STYLE_UJSON = 2, TT_STYLE_INDENT = 4, TT_STYLE_SORT = 8, TT_STYLE_NEWLINE = 16 };

static int64_t tt_json_style;

static const char *tt_json_named(unsigned char c) {
    const char *named = c == '"' ? "\\\"" : c == '\\' ? "\\\\" : c == '\n' ? "\\n" : c == '\r' ? "\\r" : NULL;
    if (c == '/' && (tt_json_style & TT_STYLE_UJSON)) return "\\/";
    named = named ? named : c == '\t' ? "\\t" : c == '\b' ? "\\b" : c == '\f' ? "\\f" : NULL;
    return named;
}

static uint64_t tt_json_stops(uint64_t w, uint64_t above) {
    uint64_t found = tt_swar_has(w, '"') | tt_swar_has(w, '\\') | tt_swar_below(w, 0x20) | (w & above);
    if (above) found |= tt_swar_has(w, 0x7f);
    return tt_json_style & TT_STYLE_UJSON ? found | tt_swar_has(w, '/') : found;
}

static int64_t tt_json_run(const char *p, int64_t n, uint64_t above) {
    int64_t i = 0;
    while (i + 8 <= n && !tt_json_stops(tt_swar_load(p + i), above)) i += 8;
    while (i < n && !(tt_json_stops(tt_swar_fill((unsigned char)p[i]), above) & 0x80)) i++;
    return i;
}

static void tt_json_put_escape(tt_text *o, uint32_t c) {
    const char *named = c < 0x80 ? tt_json_named((unsigned char)c) : NULL;
    char esc[8];
    if (!named) snprintf(esc, sizeof esc, "\\u%04x", (unsigned)c & 0xffff);
    tt_json_puts(o, named ? named : esc);
}

static void tt_json_put_str(tt_text *o, const char *p, int64_t n) {
    tt_text_byte(o, '"');
    for (int64_t i = 0; i < n; i++) {
        int64_t run = tt_json_run(p + i, n - i, 0);
        tt_text_put(o, p + i, (size_t)run);
        i += run;
        if (i < n) tt_json_put_escape(o, (unsigned char)p[i]);
    }
    tt_text_byte(o, '"');
}

static void tt_json_quote(tt_text *out, const char *text) { tt_json_put_str(out, text, (int64_t)strlen(text)); }

static void tt_json_put_text(tt_text *o, tt_str *s) { tt_json_put_str(o, s->ptr, s->len); }

static bool tt_json_bad_float;
static bool tt_json_keep;

static const char *tt_json_token(double v) { return isnan(v) ? "NaN" : v > 0 ? "Infinity" : "-Infinity"; }

static int64_t tt_json_token_at(const char *p, int64_t n, int64_t i) {
    for (; i < n; i++) {
        if (p[i] == '"') {
            for (i++; i < n && p[i] != '"'; i++) i += p[i] == '\\';
        } else if (p[i] == 'N' || p[i] == 'I' || p[i] == '@') {
            return i;
        }
    }
    return -1;
}

static bool tt_json_has_token(const char *p, int64_t n) {
    bool maybe = n > 0 && (memchr(p, 'N', (size_t)n) || memchr(p, 'I', (size_t)n));
    maybe = maybe || (TT_ERROR_DETAILS && n > 0 && memchr(p, '@', (size_t)n));
    return maybe && tt_json_token_at(p, n, 0) >= 0;
}

static void tt_json_refuse_kept(void) {
    tt_raise(TT_TYPE_ERROR, "the `ctx` or `input` of an error holds an object that is not JSON serializable", 0);
}

static void tt_json_put_raw(tt_text *o, const char *p, int64_t n, bool python) {
    int64_t from = 0;
    if (!tt_json_keep && tt_json_has_token(p, n)) {
        for (int64_t at; (at = tt_json_token_at(p, n, from)) >= 0;) {
            if (p[at] == '@') {
                tt_json_refuse_kept();
                return;
            }
            int64_t end = at > from && p[at - 1] == '-' ? at - 1 : at;
            tt_text_put(o, p + from, (size_t)(end - from));
            tt_json_puts(o, "null");
            from = at + (p[at] == 'N' ? 3 : 8);
        }
        tt_json_bad_float = tt_json_bad_float || (python && !(tt_json_style & TT_STYLE_ORJSON));
    }
    tt_text_put(o, &p[from], (size_t)(n - from));
}

static int tt_json_ryu(char *buf, double v) {
    char digits[TT_DIGITS];
    int len, kk = tt_shortest_digits(fabs(v), digits, &len) + 1, at = 0;
    if (signbit(v)) buf[at++] = '-';
    if (kk >= len && kk <= 16) {
        memcpy(buf + at, digits, (size_t)len);
        memset(buf + at + len, '0', (size_t)(kk - len));
        at += kk;
        at += snprintf(buf + at, 4, ".0");
    } else if (kk > 0 && kk <= 16) {
        memcpy(buf + at, digits, (size_t)kk);
        buf[at + kk] = '.';
        memcpy(buf + at + kk + 1, digits + kk, (size_t)(len - kk));
        at += len + 1;
    } else if (kk > -5 && kk <= 0) {
        at += snprintf(buf + at, 4, "0.");
        memset(buf + at, '0', (size_t)(-kk));
        memcpy(buf + at - kk, digits, (size_t)len);
        at += len - kk;
    } else {
        buf[at++] = digits[0];
        if (len > 1) buf[at++] = '.';
        memcpy(buf + at, digits + 1, (size_t)(len - 1));
        at += len - 1;
        at += snprintf(buf + at, 8, "e%+d", kk - 1);
    }
    buf[at] = '\0';
    return at;
}

static void tt_json_put_float(tt_text *o, double v, bool python) {
    char buf[64];
    bool orjson = (tt_json_style & TT_STYLE_ORJSON) != 0;
    if (!isfinite(v)) {
        tt_json_bad_float = tt_json_bad_float || (python && !orjson && !tt_json_keep);
        tt_json_puts(o, tt_json_keep ? tt_json_token(v) : "null");
        return;
    }
    int n = python && !orjson ? tt_format_float(buf, sizeof buf, v) : tt_json_ryu(buf, v);
    tt_text_put(o, buf, (size_t)n);
}

static void tt_json_put_uuid(tt_text *o, const tt_json *n) {
    char shown[40];
    int at = 0;
    for (int64_t i = 0; i < n->len; i++) {
        if (n->ptr[i] == '-') continue;
        if (at == 8 || at == 13 || at == 18 || at == 23) shown[at++] = '-';
        shown[at++] = (char)tt_tolower((unsigned char)n->ptr[i]);
    }
    tt_json_put_str(o, shown, at);
}

static void tt_json_put_real(tt_text *o, double v, bool python, bool held) {
    char buf[64];
    if (isfinite(v) == held) {
        tt_json_put_float(o, v, python);
        return;
    }
    if (!held) tt_format_float(buf, sizeof buf, v);
    tt_json_puts(o, held ? tt_json_token(v) : buf);
}

static void tt_json_put_as(tt_text *o, const tt_json *n, bool python, bool held);

static void tt_json_put_name(tt_text *o, const tt_json *name, bool python, bool held) {
    if (name->kind == TT_JSON_STR) {
        tt_json_put_str(o, name->ptr, name->len);
        return;
    }
    bool whole = held || tt_json_keep;
    tt_text_byte(o, whole ? '@' : '"');
    tt_json_put_as(o, name, python, held);
    if (!whole) tt_text_byte(o, '"');
}

static void tt_json_put_items(tt_text *o, const tt_json *n, bool python, bool held) {
    bool list = n->kind != TT_JSON_OBJECT;
    if (n->kind == TT_JSON_KEPT) tt_text_byte(o, '@');
    tt_text_byte(o, list ? '[' : '{');
    for (int64_t i = 0; i < n->len; i++) {
        if (i) tt_text_byte(o, ',');
        if (!list) {
            tt_json name = tt_json_name(n, i);
            tt_json_put_name(o, &name, python, held);
            tt_text_byte(o, ':');
        }
        tt_json item = tt_json_at(n, i);
        tt_json_put_as(o, &item, python, held);
    }
    tt_text_byte(o, list ? ']' : '}');
}

static void tt_json_unwritten(const tt_json *n, int line) {
    tt_json name = tt_json_class(n);
    tt_raise_said(TT_TYPE_ERROR, line, "Object of type %.*s is not JSON serializable", (int)name.len, name.ptr);
}

static void tt_json_put_kept(tt_text *o, const tt_json *n, bool python, bool held) {
    if (tt_json_traits(n) & TT_KEPT_LENT) {
        tt_json name = tt_json_class(n);
        tt_json_put_as(o, &name, python, held);
        return;
    }
    if (held || tt_json_keep) {
        tt_json_put_items(o, n, python, held);
        return;
    }
    if (!tt_json_typed(n)) {
        tt_json_refuse_kept();
        return;
    }
    tt_json plain = tt_json_at(n, TT_KEPT_JSON);
    if (plain.kind == TT_JSON_NULL) tt_json_unwritten(n, 0);
    else tt_json_put_as(o, &plain, python, held);
}

static void tt_json_put_as(tt_text *o, const tt_json *n, bool python, bool held) {
    if (n->kind == TT_JSON_NULL) tt_json_puts(o, "null");
    else if (n->kind == TT_JSON_BOOL) tt_json_puts(o, n->b ? "true" : "false");
    else if (n->kind == TT_JSON_INT && n->big) tt_text_put(o, n->ptr, (size_t)n->len);
    else if (n->kind == TT_JSON_INT) tt_json_put_int(o, n->i);
    else if (n->kind == TT_JSON_FLOAT) tt_json_put_real(o, n->f, python, held);
    else if (n->kind == TT_JSON_STR) tt_json_put_str(o, n->ptr, n->len);
    else if (n->kind == TT_JSON_UUID) tt_json_put_uuid(o, n);
    else if (n->kind == TT_JSON_KEPT) tt_json_put_kept(o, n, python, held);
    else tt_json_put_items(o, n, python, held);
}

static void tt_json_put_node(tt_text *o, const tt_json *n, bool python) { tt_json_put_as(o, n, python, true); }

static void tt_json_put_tree(tt_text *o, const tt_JsonTree *v, bool python) {
    tt_json n = tt_any_seen(v);
    tt_json_put_as(o, &n, python, false);
}

static tt_JsonTree tt_json_tree(const tt_json *n) {
    if (n->kind != TT_JSON_UUID) return tt_any_of(n);
    tt_text shown = {0};
    tt_json_put_uuid(&shown, n);
    tt_JsonTree made = tt_any_string(TT_JSON_STR, shown.ptr + 1, (int64_t)shown.len - 2);
    tt_free(shown.ptr);
    return made;
}

typedef struct tt_loc {
    const struct tt_loc *up;
    const char *name;
    int64_t index;
} tt_loc;

static bool tt_json_same_text(const tt_json *a, const tt_json *b) {
    return a->len == b->len && (a->len == 0 || memcmp(a->ptr, b->ptr, (size_t)a->len) == 0);
}

static tt_loc tt_loc_key(const tt_loc *up, const tt_json *key) {
    if (key->kind == TT_JSON_INT && !key->big) return (tt_loc){up, NULL, key->i};
    const char *named = key->kind == TT_JSON_NULL ? "None" : key->b ? "True" : "False";
    if (key->kind == TT_JSON_NULL || key->kind == TT_JSON_BOOL) return (tt_loc){up, named, (int64_t)strlen(named)};
    return (tt_loc){up, key->len ? key->ptr : "", key->len};
}

struct tt_errors {
    tt_text data;
    int64_t count;
    bool json_mode, held, objects, fronted, kept;
    int degree, line;
    int64_t fields, most;
};
typedef struct tt_errors tt_errors;

static tt_errors tt_errors_like(const tt_errors *e) {
    return (tt_errors){.json_mode = e->json_mode, .held = e->held, .objects = e->objects, .kept = e->kept, .line = e->line};
}

static void tt_loc_put(tt_text *o, const tt_loc *l) {
    if (!l) return;
    tt_loc_put(o, l->up);
    if (l->up) tt_text_byte(o, ',');
    if (l->name) tt_json_put_str(o, l->name, l->index > 0 ? l->index : (int64_t)strlen(l->name));
    else tt_json_put_int(o, l->index);
}

static void tt_errors_add(tt_errors *e, const char *type, const tt_loc *loc, tt_str msg, tt_json *input, tt_str ctx_json) {
    tt_text *o = &e->data;
    if (e->count++) tt_text_byte(o, ',');
    tt_json_puts(o, "{\"type\":\"");
    tt_json_puts(o, type);
    tt_json_puts(o, "\",\"loc\":[");
    tt_loc_put(o, loc);
    tt_json_puts(o, "],\"msg\":");
    tt_json_put_str(o, msg.ptr, msg.len);
    tt_json_puts(o, ",\"input\":");
    if (input) tt_json_put_node(o, input, !e->json_mode);
    else tt_json_puts(o, "null");
    if (ctx_json.len) {
        tt_json_puts(o, ",\"ctx\":");
        tt_text_put(o, ctx_json.ptr, (size_t)ctx_json.len);
    }
    tt_text_byte(o, '}');
}

static void tt_errors_addf(tt_errors *e, const char *type, const tt_loc *loc, tt_json *input, const char *ctx, const char *fmt, ...) {
    tt_text msg = {0};
    va_list args;
    va_start(args, fmt);
    tt_text_say(&msg, fmt, args);
    va_end(args);
    tt_str ctx_text = ctx ? tt_str_view(ctx, (int64_t)strlen(ctx)) : tt_ascii_view("", 0);
    tt_errors_add(e, type, loc, tt_str_view(msg.ptr, (int64_t)msg.len), input, ctx_text);
    tt_free(msg.ptr);
}

static void tt_errors_drop(tt_errors *e) {
    tt_free(e->data.ptr);
    *e = (tt_errors){0};
}

static void tt_errors_merge(tt_errors *to, tt_errors *from) {
    if (from->count) {
        if (to->count) tt_text_put(&to->data, ",", 1);
        tt_text_put(&to->data, from->data.ptr, from->data.len);
        to->count += from->count;
    }
    tt_errors_drop(from);
}

static void tt_errors_json(tt_errors *e, tt_text *out) {
    tt_json_puts(out, "{\"detail\":[");
    tt_text_put(out, e->data.ptr, e->data.len);
    tt_json_puts(out, "]}");
}

static tt_json tt_json_text_node(const char *s, int64_t n) { return (tt_json){.kind = TT_JSON_STR, .ptr = s, .len = n}; }

static void tt_json_kept_parts(tt_json *parts, tt_json repr, tt_json text, tt_json json, tt_json name) {
    parts[TT_KEPT_REPR] = repr;
    parts[TT_KEPT_STR] = text;
    parts[TT_KEPT_JSON] = json;
    parts[TT_KEPT_NAME] = parts[TT_KEPT_CLASS] = name;
    parts[TT_KEPT_TRAITS] = (tt_json){.kind = TT_JSON_INT};
}

static void tt_errors_bytes_invalid(tt_errors *e, const tt_json_doc *d, const tt_loc *loc, tt_str msg, tt_str ctx) {
    tt_text repr = {0};
    tt_bytes given = tt_str_view(d->text, d->text_len);
    tt_text *was = tt_capture(&repr);
    tt_repr_bytes(&given);
    tt_capture(was);
    tt_json parts[TT_KEPT_PARTS], shown = tt_json_text_node(repr.ptr, (int64_t)repr.len);
    tt_json json = tt_json_utf8_valid(d->text, d->text_len) ? tt_json_text_node(d->text, d->text_len) : (tt_json){0};
    tt_json_kept_parts(parts, shown, shown, json, tt_json_text_node("bytes", 5));
    tt_json raw = {.kind = TT_JSON_KEPT, .items = parts, .len = TT_KEPT_PARTS};
    tt_errors_add(e, "json_invalid", loc, msg, &raw, ctx);
    tt_free(repr.ptr);
}

static void tt_errors_json_invalid(tt_errors *e, tt_json_doc *d, bool bytes, const tt_loc *loc) {
    tt_text what = {0}, ctx = {0};
    tt_json_describe(d, &what);
    tt_json_puts(&ctx, "{\"error\":");
    tt_json_put_str(&ctx, what.ptr, (int64_t)what.len);
    tt_json_puts(&ctx, "}");
    tt_json empty = {.kind = TT_JSON_OBJECT}, raw = {.kind = TT_JSON_STR, .ptr = d->text, .len = d->text_len};
    tt_loc at = {loc, NULL, tt_json_error_chars(d)};
    if (d->python) {
        tt_errors_add(e, "json_invalid", &at, tt_ascii_view("JSON decode error", 17), &empty, tt_str_view(ctx.ptr, (int64_t)ctx.len));
    } else {
        tt_text msg = {0};
        tt_json_puts(&msg, "Invalid JSON: ");
        tt_text_put(&msg, what.ptr, what.len);
        tt_str said = tt_str_view(msg.ptr, (int64_t)msg.len), about = tt_str_view(ctx.ptr, (int64_t)ctx.len);
        if (bytes) tt_errors_bytes_invalid(e, d, loc, said, about);
        else tt_errors_add(e, "json_invalid", loc, said, &raw, about);
        tt_free(msg.ptr);
    }
    tt_free(what.ptr);
    tt_free(ctx.ptr);
}
