enum { TT_EXACT, TT_STRICT, TT_LAX };

enum { TT_DUMP_NAMES = 1, TT_DUMP_PRESENT = 2, TT_DUMP_CHANGED = 4, TT_DUMP_GIVEN = 8, TT_DUMP_PYTHON = 16, TT_DUMP_NO_COMPUTED = 32 };

static bool tt_json_python_floats;
static int tt_json_in_model;

static bool tt_json_jsonable(void) { return tt_json_python_floats && !tt_json_in_model; }

static void tt_json_refused(int line) {
    tt_raise(TT_VALUE_ERROR, "Out of range float values are not JSON compliant", line);
}

static void tt_json_unfit(tt_text *out, int line) {
    if (!tt_json_bad_float || tt_unwinding) return;
    tt_free(out->ptr);
    *out = (tt_text){0};
    tt_json_refused(line);
}

static int64_t tt_dump_flags;

typedef struct tt_dump_node tt_dump_node;
static const tt_dump_node *tt_dump_inc;
static const tt_dump_node *tt_dump_exc;

typedef struct {
    int64_t flags, style;
    bool python, keep, bad;
    int in_model;
    const tt_dump_node *inc, *exc;
} tt_writing;

static void tt_writing_set(const tt_writing *w) {
    tt_dump_flags = w->flags;
    tt_json_style = w->style;
    tt_json_python_floats = w->python;
    tt_json_keep = w->keep;
    tt_json_bad_float = w->bad;
    tt_json_in_model = w->in_model;
    tt_dump_inc = w->inc;
    tt_dump_exc = w->exc;
}

static tt_writing tt_writing_now(void) {
    return (tt_writing){tt_dump_flags, tt_json_style, tt_json_python_floats, tt_json_keep, tt_json_bad_float, tt_json_in_model, tt_dump_inc, tt_dump_exc};
}

#ifdef TT_MODULE
static void *tt_writing_out(void) {
    tt_writing *was = malloc(sizeof *was);
    if (!was) tt_out_of_memory();
    *was = tt_writing_now();
    tt_writing_set(&(tt_writing){0});
    return was;
}

static void tt_writing_in(void *kept) {
    tt_writing_set(kept ? kept : &(tt_writing){0});
    free(kept);
}

static const tt_beside tt_writing_beside = {tt_writing_out, tt_writing_in};
#define TT_WRITING_BESIDE tt_beside_call = &tt_writing_beside
#else
#define TT_WRITING_BESIDE (void)0
#endif

static tt_writing tt_writing_begin(void) {
    tt_writing was = tt_writing_now();
    tt_writing_set(&(tt_writing){0});
    TT_WRITING_BESIDE;
    return was;
}

static bool tt_v_from_text(const tt_errors *e) { return e->json_mode && !e->held; }

static void tt_v_floor(tt_errors *e, int degree) {
    if (degree > e->degree) e->degree = degree;
}

static int64_t tt_v_fields(const tt_errors *e, int64_t more) { return (e->fields ? e->fields : 1) + more; }

enum {
    TT_ET_MISSING, TT_ET_EXTRA, TT_ET_MODEL_ATTRIBUTES, TT_ET_DICT, TT_ET_LIST, TT_ET_TUPLE, TT_ET_SET, TT_ET_FROZEN, TT_ET_FINITE,
    TT_ET_STRING, TT_ET_INT, TT_ET_INT_PARSING, TT_ET_INT_SIZE, TT_ET_INT_FRACTION, TT_ET_INT_OVERFLOW, TT_ET_FLOAT,
    TT_ET_FLOAT_PARSING, TT_ET_BOOL, TT_ET_BOOL_PARSING
};

static const struct {
    const char *type, *msg, *json_msg;
} tt_etypes[] = {
    [TT_ET_MISSING] = {"missing", "Field required", NULL},
    [TT_ET_EXTRA] = {"extra_forbidden", "Extra inputs are not permitted", NULL},
    [TT_ET_MODEL_ATTRIBUTES] = {"model_attributes_type", "Input should be a valid dictionary or object to extract fields from", "Input should be an object"},
    [TT_ET_DICT] = {"dict_type", "Input should be a valid dictionary", "Input should be an object"},
    [TT_ET_LIST] = {"list_type", "Input should be a valid list", "Input should be a valid array"},
    [TT_ET_TUPLE] = {"tuple_type", "Input should be a valid tuple", "Input should be a valid array"},
    [TT_ET_SET] = {"set_type", "Input should be a valid set", "Input should be a valid array"},
    [TT_ET_FROZEN] = {"frozen_set_type", "Input should be a valid frozenset", "Input should be a valid array"},
    [TT_ET_FINITE] = {"finite_number", "Input should be a finite number", NULL},
    [TT_ET_STRING] = {"string_type", "Input should be a valid string", NULL},
    [TT_ET_INT] = {"int_type", "Input should be a valid integer", NULL},
    [TT_ET_INT_PARSING] = {"int_parsing", "Input should be a valid integer, unable to parse string as an integer", NULL},
    [TT_ET_INT_SIZE] = {"int_parsing_size", "Unable to parse input string as an integer, exceeded maximum size", NULL},
    [TT_ET_INT_FRACTION] = {"int_from_float", "Input should be a valid integer, got a number with a fractional part", NULL},
    [TT_ET_INT_OVERFLOW] = {"int_overflow", "Input should be a valid integer that fits in 64 bits", NULL},
    [TT_ET_FLOAT] = {"float_type", "Input should be a valid number", NULL},
    [TT_ET_FLOAT_PARSING] = {"float_parsing", "Input should be a valid number, unable to parse string as a number", NULL},
    [TT_ET_BOOL] = {"bool_type", "Input should be a valid boolean", NULL},
    [TT_ET_BOOL_PARSING] = {"bool_parsing", "Input should be a valid boolean, unable to interpret input", NULL},
};

static bool tt_fail(tt_errors *e, const tt_loc *loc, tt_json *input, int id) {
    const char *msg = tt_v_from_text(e) && tt_etypes[id].json_msg ? tt_etypes[id].json_msg : tt_etypes[id].msg;
    tt_errors_add(e, tt_etypes[id].type, loc, tt_str_view(msg, (int64_t)strlen(msg)), input, tt_ascii_view("", 0));
    return false;
}

static bool tt_fail_class(tt_errors *e, const tt_loc *loc, tt_json *input, const char *name, bool dataclass) {
    const char *type = dataclass ? "dataclass_type" : "model_type";
    const char *format = dataclass ? "Input should be a dictionary or an instance of %s" : "Input should be a valid dictionary or instance of %s";
    tt_text ctx = {0};
    tt_json_puts(&ctx, "{\"class_name\":");
    tt_json_quote(&ctx, name);
    tt_json_puts(&ctx, "}");
    tt_text_put(&ctx, "", 1);
    if (tt_v_from_text(e)) tt_errors_addf(e, type, loc, input, ctx.ptr, "Input should be an object");
    else tt_errors_addf(e, type, loc, input, ctx.ptr, format, name);
    tt_free(ctx.ptr);
    return false;
}

static bool tt_fail_lost(const tt_errors *e, const char *name) {
    const char *format = "an `Any` keeps the JSON of the model it is given, which lacks the value of %s: "
                         "give the model by its own type, as `Model(field=value)`";
    if (!e->kept || !e->objects) return false;
    if (!tt_unwinding) tt_raise_said(TT_TYPE_ERROR, e->line, format, name);
    return true;
}

static bool tt_fail_model(tt_errors *e, const tt_loc *loc, tt_json *input, const char *name, bool dataclass) {
    if (dataclass || (e->json_mode && e->held)) return tt_fail_class(e, loc, input, name, dataclass);
    if (!e->json_mode) return tt_fail(e, loc, input, TT_ET_MODEL_ATTRIBUTES);
    tt_errors_addf(e, "model_type", loc, input, NULL, "Input should be an object");
    return false;
}

static bool tt_fail_expected(tt_errors *e, const char *type, const tt_loc *loc, tt_json *input, const char *expected) {
    tt_text ctx = {0};
    tt_json_puts(&ctx, "{\"expected\":");
    tt_json_quote(&ctx, expected);
    tt_json_puts(&ctx, "}");
    tt_text_put(&ctx, "", 1);
    tt_errors_addf(e, type, loc, input, ctx.ptr, "Input should be %s", expected);
    tt_free(ctx.ptr);
    return false;
}

static void tt_put_tag(tt_text *out, const tt_json *tag) {
    if (tag->kind == TT_JSON_STR) tt_text_put(out, tag->ptr, (size_t)tag->len);
    else if (tag->kind == TT_JSON_NULL || tag->kind == TT_JSON_BOOL)
        tt_json_puts(out, tag->kind == TT_JSON_NULL ? "None" : tag->b ? "True" : "False");
    else tt_json_put_node(out, tag, true);
}

static bool tt_fail_tag(tt_errors *e, const tt_loc *loc, tt_json *input, const char *key, tt_json *tag, const char *expected) {
    tt_text ctx = {0}, found = {0};
    tt_json_puts(&ctx, "{\"discriminator\":");
    tt_json_quote(&ctx, key);
    if (tag) tt_put_tag(&found, tag);
    tt_text_put(&found, "", 1);
    if (tag) {
        tt_json_puts(&ctx, ",\"tag\":");
        tt_json_put_str(&ctx, found.ptr, (int64_t)found.len - 1);
        tt_json_puts(&ctx, ",\"expected_tags\":");
        tt_json_quote(&ctx, expected);
    }
    tt_text_put(&ctx, "}", 2);
    tt_text msg = {0};
    tt_json_puts(&msg, tag ? "Input tag '" : "Unable to extract tag using discriminator ");
    if (tag) tt_text_put(&msg, found.ptr, found.len - 1);
    if (tag) tt_json_puts(&msg, "' found using ");
    tt_json_puts(&msg, key);
    if (tag) tt_json_puts(&msg, " does not match any of the expected tags: ");
    if (tag) tt_json_puts(&msg, expected);
    tt_str shown = tt_str_view(msg.ptr, (int64_t)msg.len), extra = tt_str_view(ctx.ptr, (int64_t)ctx.len - 1);
    tt_errors_add(e, tag ? "union_tag_invalid" : "union_tag_not_found", loc, shown, input, extra);
    tt_free(msg.ptr);
    tt_free(ctx.ptr);
    tt_free(found.ptr);
    return false;
}

static bool tt_fail_tuple_long(tt_errors *e, const tt_loc *loc, tt_json *input, int64_t max, int64_t actual) {
    char ctx[160];
    snprintf(ctx, sizeof ctx, "{\"field_type\":\"Tuple\",\"max_length\":%lld,\"actual_length\":%lld}", (long long)max, (long long)actual);
    tt_errors_addf(e, "too_long", loc, input, ctx, "Tuple should have at most %lld item%s after validation, not %lld", (long long)max, max == 1 ? "" : "s", (long long)actual);
    return false;
}

static tt_json tt_v_text_node(tt_str *text) {
    tt_json n = {0};
    n.kind = TT_JSON_STR;
    n.ptr = text->ptr;
    n.len = text->len;
    return n;
}

static bool tt_v_space(char c) { return c == ' ' || (c >= '\t' && c <= '\r'); }

static bool tt_v_word(const char *s, int64_t n, const char *word) {
    if (n != (int64_t)strlen(word)) return false;
    for (int64_t i = 0; i < n; i++)
        if (tt_tolower((unsigned char)s[i]) != word[i]) return false;
    return true;
}

enum { TT_PI_OK, TT_PI_SYNTAX, TT_PI_SIZE, TT_PI_BIG };

static int tt_v_int_grammar(const char *s, int64_t n, int64_t *out) {
    int64_t i = n > 0 && s[0] == '-';
    int64_t digits = n - i;
    if (i < n && s[i] == '0') {
        i++;
    } else if (tt_json_digit(s, i, n)) {
        while (tt_json_digit(s, i, n)) i++;
    } else {
        return TT_PI_SYNTAX;
    }
    if (i != n) return TT_PI_SYNTAX;
    if (digits > 4300) return TT_PI_SIZE;
    return tt_json_fits(s, 0, n, out) ? TT_PI_OK : TT_PI_BIG;
}

static const char *tt_v_zeros(const char *t, int64_t *m) {
    int64_t i = 0;
    while (i < *m && (t[i] == '0' || t[i] == '_')) i++;
    if (i == *m) {
        *m = 1;
        return t + i - 1;
    }
    if (t[i] >= '1' && t[i] <= '9') {
        *m -= i;
        return t + i;
    }
    if (t[i] != '.') return NULL;
    *m -= i - 1;
    return t + i - 1;
}

static int64_t tt_v_decimal_zeros(const char *t, int64_t m) {
    const char *dot = memchr(t, '.', (size_t)m);
    if (!dot || dot + 1 == t + m) return m;
    for (const char *c = dot + 1; c < t + m; c++)
        if (*c != '0') return m;
    return dot - t;
}

static int64_t tt_v_unscore(const char *t, int64_t m, char *buf) {
    bool valid = memchr(t, '_', (size_t)m) && t[0] != '_' && t[m - 1] != '_';
    for (int64_t k = 0; valid && k + 1 < m; k++) valid = !(t[k] == '_' && t[k + 1] == '_');
    int64_t w = 0;
    for (int64_t k = 0; k < m; k++)
        if (!valid || t[k] != '_') buf[w++] = t[k];
    return w;
}

static int tt_v_int_clean(const char *s, int64_t n, int64_t *out) {
    const char *u = s;
    int64_t k = tt_trim_white(&u, n);
    bool neg = k > 0 && u[0] == '-';
    int64_t a = k > 0 && (u[0] == '+' || u[0] == '-');
    if (k > a && (u[a] == '-' || u[a] == '+')) return TT_PI_SYNTAX;
    int64_t m = k - a;
    const char *t = u + a;
    if (m == 0 || !(t[0] >= '0' && t[0] <= '9')) return TT_PI_SYNTAX;
    if (t[0] == '0') t = tt_v_zeros(t, &m);
    if (!t) return TT_PI_SYNTAX;
    m = tt_v_decimal_zeros(t, m);
    char *buf = tt_alloc((size_t)tt_size(1, m, 1));
    int64_t w = tt_v_unscore(t, m, buf + 1);
    buf[0] = '-';
    int r = w + neg == n ? TT_PI_SYNTAX : tt_v_int_grammar(buf + !neg, w + neg, out);
    tt_free(buf);
    return r;
}

static int tt_v_text_int(const char *s, int64_t n, int64_t *out) {
    int r = tt_v_int_grammar(s, n, out);
    return r == TT_PI_SYNTAX ? tt_v_int_clean(s, n, out) : r;
}

static int tt_v_float_int(double f, int64_t *out) {
    if (!isfinite(f)) return TT_ET_FINITE;
    if (fmod(f, 1.0) != 0.0) return TT_ET_INT_FRACTION;
    if (!(f > -9223372036854775808.0 && f < 9223372036854775808.0)) return TT_ET_INT_SIZE;
    *out = (int64_t)f;
    return -1;
}

static int tt_v_str_int(const tt_json *node, int64_t *out) {
    int r = tt_v_text_int(node->ptr, node->len, out);
    return r == TT_PI_OK ? -1 : r == TT_PI_SYNTAX ? TT_ET_INT_PARSING : r == TT_PI_SIZE ? TT_ET_INT_SIZE : TT_ET_INT_OVERFLOW;
}

static bool tt_json_read_int(tt_json *node, int64_t *out, tt_errors *e, const tt_loc *loc) {
    int64_t v = 0;
    int bad = -1;
    if (node->kind == TT_JSON_INT && node->big) {
        bad = TT_ET_INT_OVERFLOW;
    } else if (node->kind == TT_JSON_INT) {
        v = node->i;
    } else {
        tt_v_floor(e, TT_LAX);
        if (node->kind == TT_JSON_BOOL) v = node->b;
        else if (node->kind == TT_JSON_FLOAT) bad = tt_v_float_int(node->f, &v);
        else if (node->kind == TT_JSON_STR) bad = tt_v_str_int(node, &v);
        else bad = TT_ET_INT;
    }
    if (bad >= 0) return tt_fail(e, loc, node, bad);
    *out = v;
    return true;
}

static bool tt_v_past_int(const tt_json *node, bool text) {
    int64_t v;
    if (node->kind == TT_JSON_STR) return !text && tt_v_text_int(node->ptr, node->len, &v) == TT_PI_BIG;
    return node->kind == TT_JSON_INT && node->big;
}

static bool tt_v_rust_float(const char *s, int64_t n, double *out) {
    int64_t i = 0;
    bool neg = n > 0 && s[0] == '-';
    if (n > 0 && (s[0] == '-' || s[0] == '+')) i++;
    if (tt_v_word(s + i, n - i, "inf") || tt_v_word(s + i, n - i, "infinity")) {
        *out = neg ? -INFINITY : INFINITY;
        return true;
    }
    if (tt_v_word(s + i, n - i, "nan")) {
        *out = NAN;
        return true;
    }
    int64_t j = i, digits = 0;
    for (; tt_json_digit(s, j, n); j++) digits++;
    if (j < n && s[j] == '.')
        for (j++; tt_json_digit(s, j, n); j++) digits++;
    if (!digits) return false;
    if (j < n && (s[j] == 'e' || s[j] == 'E')) {
        j++;
        if (j < n && (s[j] == '+' || s[j] == '-')) j++;
        if (!tt_json_digit(s, j, n)) return false;
        while (tt_json_digit(s, j, n)) j++;
    }
    if (j != n) return false;
    *out = tt_json_strtod(s, n);
    return true;
}

static bool tt_v_text_float(const char *s, int64_t n, double *out) {
    const char *u = s;
    int64_t k = tt_trim_white(&u, n);
    if (tt_v_rust_float(u, k, out)) return true;
    char *buf = tt_alloc((size_t)tt_size(1, n, 1));
    int64_t w = tt_v_unscore(s, n, buf);
    bool ok = w != n && tt_v_rust_float(buf, w, out);
    tt_free(buf);
    return ok;
}

static bool tt_json_read_float(tt_json *node, double *out, tt_errors *e, const tt_loc *loc) {
    double v = 0;
    if (node->kind == TT_JSON_FLOAT) {
        v = node->f;
    } else if (node->kind == TT_JSON_INT) {
        tt_v_floor(e, TT_STRICT);
        v = node->big ? tt_json_strtod(node->ptr, node->len) : (double)node->i;
    } else if (node->kind == TT_JSON_BOOL) {
        tt_v_floor(e, TT_LAX);
        v = node->b;
    } else if (node->kind == TT_JSON_STR) {
        tt_v_floor(e, TT_LAX);
        if (!tt_v_text_float(node->ptr, node->len, &v)) return tt_fail(e, loc, node, TT_ET_FLOAT_PARSING);
    } else {
        return tt_fail(e, loc, node, TT_ET_FLOAT);
    }
    *out = v;
    return true;
}

static bool tt_v_str_bool(const tt_json *node, bool *out) {
    static const char *const no[] = {"0", "off", "f", "false", "n", "no"}, *const yes[] = {"1", "on", "t", "true", "y", "yes"};
    for (int k = 0; k < 6; k++) {
        if (tt_v_word(node->ptr, node->len, no[k])) return *out = false, true;
        if (tt_v_word(node->ptr, node->len, yes[k])) return *out = true, true;
    }
    return false;
}

static bool tt_json_read_bool(tt_json *node, bool *out, tt_errors *e, const tt_loc *loc) {
    int64_t n = 0;
    if (node->kind == TT_JSON_BOOL) {
        *out = node->b;
        return true;
    }
    tt_v_floor(e, TT_LAX);
    if (node->kind == TT_JSON_STR) {
        if (tt_v_str_bool(node, out)) return true;
        return tt_fail(e, loc, node, TT_ET_BOOL_PARSING);
    }
    if (node->kind == TT_JSON_FLOAT && isfinite(node->f) && fabs(node->f) < 9.0e18 && node->f == floor(node->f)) n = (int64_t)node->f;
    else if (node->kind == TT_JSON_INT && !node->big) n = node->i;
    else if (node->kind != TT_JSON_INT) return tt_fail(e, loc, node, TT_ET_BOOL);
    else n = 2;
    if (n != 0 && n != 1) return tt_fail(e, loc, node, TT_ET_BOOL_PARSING);
    *out = n == 1;
    return true;
}

static bool tt_json_read_str(tt_json *node, tt_str *out, tt_errors *e, const tt_loc *loc) {
    if (node->kind != TT_JSON_STR) return tt_fail(e, loc, node, TT_ET_STRING);
    *out = tt_str_new(node->ptr, node->len);
    return true;
}

static void tt_json_write_int(tt_text *out, int64_t *v) { tt_json_put_int(out, *v); }
static void tt_json_write_float(tt_text *out, double *v) { tt_json_put_float(out, *v, tt_json_python_floats); }
static void tt_json_write_bool(tt_text *out, bool *v) { tt_json_puts(out, *v ? "true" : "false"); }
static void tt_json_write_str(tt_text *out, tt_str *v) { tt_json_put_text(out, v); }

static bool tt_text_read_int(tt_str *text, int64_t *out, tt_errors *e, const tt_loc *loc) {
    tt_json n = tt_v_text_node(text);
    return tt_json_read_int(&n, out, e, loc);
}

static bool tt_text_read_float(tt_str *text, double *out, tt_errors *e, const tt_loc *loc) {
    tt_json n = tt_v_text_node(text);
    return tt_json_read_float(&n, out, e, loc);
}

static bool tt_text_read_bool(tt_str *text, bool *out, tt_errors *e, const tt_loc *loc) {
    tt_json n = tt_v_text_node(text);
    return tt_json_read_bool(&n, out, e, loc);
}

static bool tt_text_read_str(tt_str *text, tt_str *out, tt_errors *e, const tt_loc *loc) {
    tt_json n = tt_v_text_node(text);
    return tt_json_read_str(&n, out, e, loc);
}

typedef struct {
    int kind;
    int64_t i;
    double f;
} tt_bound;

typedef struct {
    tt_bound gt, ge, lt, le, multiple;
    bool finite;
    int64_t min_len, max_len;
    const char *pattern;
    int32_t *code;
    tt_re_unicode category;
} tt_cons;

static void tt_v_display(char *buf, double v) {
    char digits[TT_DIGITS];
    int len, e = tt_shortest_digits(fabs(v), digits, &len), at = 0;
    if (signbit(v)) buf[at++] = '-';
    if (e < 0) {
        at += snprintf(buf + at, 4, "0.");
        memset(buf + at, '0', (size_t)(-e - 1));
        memcpy(buf + at - e - 1, digits, (size_t)len);
        at += len - e - 1;
    } else {
        for (int k = 0; k <= e; k++) buf[at++] = k < len ? digits[k] : '0';
        if (len > e + 1) {
            buf[at++] = '.';
            memcpy(buf + at, digits + e + 1, (size_t)(len - e - 1));
            at += len - e - 1;
        }
    }
    buf[at] = '\0';
}

static void tt_v_bound_text(const tt_bound *b, char *buf, bool ctx) {
    if (b->kind == 1) snprintf(buf, 32, "%lld", (long long)b->i);
    else if (ctx) tt_format_float(buf, 64, b->f);
    else tt_v_display(buf, b->f);
}

static bool tt_v_bound_fail(tt_errors *e, const tt_loc *loc, tt_json *in, const char *type, const char *words, const char *key, const tt_bound *b) {
    char shown[400], plain[64], ctx[160];
    tt_v_bound_text(b, shown, false);
    tt_v_bound_text(b, plain, true);
    snprintf(ctx, sizeof ctx, "{\"%s\":%s}", key, plain);
    tt_errors_addf(e, type, loc, in, ctx, "Input should be %s %s", words, shown);
    return false;
}

static int tt_v_order(const tt_bound *b, bool is_int, int64_t iv, double fv) {
    if (is_int && b->kind == 1) return (iv > b->i) - (iv < b->i);
    double x = is_int ? (double)iv : fv, y = b->kind == 1 ? (double)b->i : b->f;
    return (x > y) - (x < y);
}

static bool tt_v_multiple(const tt_bound *b, bool is_int, int64_t iv, double fv) {
    if (is_int && b->kind == 1) return b->i == -1 || (b->i != 0 && iv % b->i == 0);
    double x = is_int ? (double)iv : fv, m = b->kind == 1 ? (double)b->i : b->f;
    return fabs(x - round(x / m) * m) <= 1e-9;
}

static bool tt_v_check_number(const tt_cons *c, bool is_int, int64_t iv, double fv, tt_json *in, tt_errors *e, const tt_loc *loc) {
    if (c->finite && !is_int && !isfinite(fv)) {
        tt_errors_addf(e, "finite_number", loc, in, "", "Input should be a finite number");
        return false;
    }
    if (c->multiple.kind && !tt_v_multiple(&c->multiple, is_int, iv, fv))
        return tt_v_bound_fail(e, loc, in, "multiple_of", "a multiple of", "multiple_of", &c->multiple);
    bool unordered = !is_int && isnan(fv);
    if (c->le.kind && (unordered || tt_v_order(&c->le, is_int, iv, fv) > 0))
        return tt_v_bound_fail(e, loc, in, "less_than_equal", "less than or equal to", "le", &c->le);
    if (c->lt.kind && tt_v_order(&c->lt, is_int, iv, fv) >= 0)
        return tt_v_bound_fail(e, loc, in, "less_than", "less than", "lt", &c->lt);
    if (c->ge.kind && (unordered || tt_v_order(&c->ge, is_int, iv, fv) < 0))
        return tt_v_bound_fail(e, loc, in, "greater_than_equal", "greater than or equal to", "ge", &c->ge);
    if (c->gt.kind && tt_v_order(&c->gt, is_int, iv, fv) <= 0)
        return tt_v_bound_fail(e, loc, in, "greater_than", "greater than", "gt", &c->gt);
    return true;
}

static bool tt_v_check_chars(const tt_cons *c, int64_t chars, tt_json *in, tt_errors *e, const tt_loc *loc) {
    char ctx[64];
    if (c->min_len >= 0 && chars < c->min_len) {
        snprintf(ctx, sizeof ctx, "{\"min_length\":%lld}", (long long)c->min_len);
        tt_errors_addf(e, "string_too_short", loc, in, ctx, "String should have at least %lld character%s", (long long)c->min_len, c->min_len == 1 ? "" : "s");
        return false;
    }
    if (c->max_len >= 0 && chars > c->max_len) {
        snprintf(ctx, sizeof ctx, "{\"max_length\":%lld}", (long long)c->max_len);
        tt_errors_addf(e, "string_too_long", loc, in, ctx, "String should have at most %lld character%s", (long long)c->max_len, c->max_len == 1 ? "" : "s");
        return false;
    }
    return true;
}

static bool tt_v_check_items(const tt_cons *c, int64_t n, const char *what, tt_json *in, tt_errors *e, const tt_loc *loc) {
    char ctx[160];
    bool few = c->min_len >= 0 && n < c->min_len;
    if (!few && !(c->max_len >= 0 && n > c->max_len)) return true;
    int64_t limit = few ? c->min_len : c->max_len;
    bool stopped = !few && (strcmp(what, "Tuple") != 0 && strcmp(what, "List") != 0 && strcmp(what, "Value") != 0);
    char count[24], actual[24];
    snprintf(count, sizeof count, "%lld", (long long)n);
    snprintf(actual, sizeof actual, "%s", stopped ? "null" : count);
    snprintf(ctx, sizeof ctx, "{\"field_type\":\"%s\",\"%s_length\":%lld,\"actual_length\":%s}", what, few ? "min" : "max", (long long)limit, actual);
    tt_errors_addf(e, few ? "too_short" : "too_long", loc, in, ctx, "%s should have at %s %lld item%s after validation, not %s", what, few ? "least" : "most", (long long)limit, limit == 1 ? "" : "s", stopped ? "more" : count);
    return false;
}

static bool tt_v_check_pattern(const tt_cons *c, const tt_str *s, tt_json *in, tt_errors *e, const tt_loc *loc) {
    if (!c->pattern || tt_regex_search(c->code, c->category, s->ptr, s->len)) return true;
    tt_text ctx = {0};
    tt_json_puts(&ctx, "{\"pattern\":");
    tt_json_put_str(&ctx, c->pattern, (int64_t)strlen(c->pattern));
    tt_json_puts(&ctx, "}");
    tt_text_put(&ctx, "", 1);
    tt_errors_addf(e, "string_pattern_mismatch", loc, in, ctx.ptr, "String should match pattern '%s'", c->pattern);
    tt_free(ctx.ptr);
    return false;
}

static bool tt_v_check_str(const tt_cons *c, const tt_str *s, tt_json *in, tt_errors *e, const tt_loc *loc) {
    return tt_v_check_chars(c, s->chars, in, e, loc) && tt_v_check_pattern(c, s, in, e, loc);
}

static bool tt_v_list_fits(int64_t max, const char *what, tt_json *in, tt_errors *e, const tt_loc *loc) {
    if (in->kind != TT_JSON_LIST || in->len <= max) return true;
    tt_cons c = {.min_len = -1, .max_len = max};
    return tt_v_check_items(&c, in->len, what, in, e, loc);
}

typedef struct {
    int64_t most, count, len;
} tt_v_bound;

static tt_v_bound tt_v_bounded(tt_errors *e) {
    tt_v_bound bound = {e->most, e->count, (int64_t)e->data.len};
    e->most = 0;
    return bound;
}

static bool tt_v_past(const tt_v_bound *bound, int64_t len, const char *what, tt_json *in, tt_errors *e, const tt_loc *loc) {
    if (bound->most == 0 || len < bound->most) return false;
    e->count = bound->count;
    e->data.len = bound->len;
    tt_cons c = {.min_len = -1, .max_len = bound->most - 1};
    return !tt_v_check_items(&c, in->len > c.max_len ? in->len : len, what, in, e, loc);
}

static bool tt_v_ended(tt_errors *e, bool read) {
    e->most = 0;
    return read;
}

static bool tt_v_used(const char *const *used, int64_t count, const tt_json *name) {
    for (int64_t i = 0; i < count; i++)
        if (used[i] && (int64_t)strlen(used[i]) == name->len && memcmp(used[i], name->ptr, (size_t)name->len) == 0) return true;
    return false;
}

static bool tt_v_int_choice(tt_json *node, bool text, int64_t *out, const tt_loc *loc) {
    if (!text && node->kind == TT_JSON_STR) return false;
    tt_errors lax = {0};
    bool found = tt_json_read_int(node, out, &lax, loc);
    tt_errors_drop(&lax);
    return found;
}

static bool tt_v_chosen(const tt_json *node, tt_errors *e) {
    if (node->kind != TT_JSON_INT) tt_v_floor(e, TT_LAX);
    return true;
}

static bool tt_v_strip(tt_str *v) {
    tt_str kept = tt_trimmed(v, 0);
    tt_drop_str(v);
    *v = kept;
    return true;
}

static tt_str tt_json_text(const tt_json *node) { return tt_str_view(node->ptr, node->len); }

static bool tt_nat_fail(
    tt_errors *e, const char *type, const tt_loc *loc, tt_json *input, const char *msg, const char *ctx
) {
    tt_str text = tt_str_view(msg, (int64_t)strlen(msg));
    tt_str extra = ctx ? tt_str_view(ctx, (int64_t)strlen(ctx)) : tt_no_str();
    tt_errors_add(e, type, loc, text, input, extra);
    return false;
}

static void tt_nat_quiet(void) {
    tt_drop_raised();
}

static bool tt_fail_why(
    tt_errors *e, const char *type, const tt_loc *loc, tt_json *input, const char *head, const char *why
) {
    tt_text ctx = {0};
    tt_json_puts(&ctx, "{\"error\":");
    tt_json_quote(&ctx, why);
    tt_json_puts(&ctx, "}");
    tt_text_put(&ctx, "", 1);
    tt_errors_addf(e, type, loc, input, ctx.ptr, "%s%s", head, why);
    tt_free(ctx.ptr);
    return false;
}
