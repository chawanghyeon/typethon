typedef struct {
    const char *why;
    int64_t root_end, name_end, spec, spec_end, end;
    uint32_t conversion;
    bool nested;
} tt_field;

static int64_t tt_field_brace(tt_str *t, int64_t at) {
    while (at < t->len && t->ptr[at] != '{' && t->ptr[at] != '}') at++;
    return at;
}

static bool tt_field_doubled(tt_str *t, int64_t at) { return at + 1 < t->len && t->ptr[at + 1] == t->ptr[at]; }

static void tt_field_specified(tt_field *f, tt_str *t, int64_t i) {
    f->spec = i;
    for (int64_t open = 1; i < t->len; i++) {
        if (t->ptr[i] == '{') {
            f->nested = true;
            open++;
        } else if (t->ptr[i] == '}' && --open == 0) {
            f->spec_end = i;
            f->end = i + 1;
            return;
        }
    }
    f->why = "unmatched '{' in format spec";
}

static void tt_field_converted(tt_field *f, tt_str *t, int64_t i) {
    if (i >= t->len) {
        f->why = "end of string while looking for conversion specifier";
        return;
    }
    int64_t w = 0;
    f->conversion = tt_char_at(t, i, &w);
    i += w;
    if (i < t->len && t->ptr[i] == '}') f->end = i + 1;
    else if (i < t->len && t->ptr[i] != ':') f->why = "expected ':' after conversion specifier";
    else tt_field_specified(f, t, i < t->len ? i + 1 : i);
}

static tt_field tt_field_read(tt_str *t, int64_t at) {
    tt_field f = {0};
    int64_t i = at;
    char c = 0;
    while (i < t->len && !f.why) {
        c = t->ptr[i++];
        if (c == '{') f.why = "unexpected '{' in field name";
        if (c == '}' || c == ':' || c == '!') break;
        if (c == '[')
            while (i < t->len && t->ptr[i] != ']') i++;
    }
    f.name_end = i - 1;
    f.root_end = at;
    while (f.root_end < f.name_end && t->ptr[f.root_end] != '.' && t->ptr[f.root_end] != '[') f.root_end++;
    if (f.why) return f;
    if (c == '}') f.end = i;
    else if (c == '!') tt_field_converted(&f, t, i);
    else if (c == ':') tt_field_specified(&f, t, i);
    else f.why = "expected '}' before end of string";
    return f;
}

static int64_t tt_field_open(tt_str *t, int64_t at, const char **why) {
    for (at = tt_field_brace(t, at); at < t->len; at = tt_field_brace(t, at + 2)) {
        if (tt_field_doubled(t, at)) continue;
        if (t->ptr[at] == '{' && at + 1 < t->len) return at + 1;
        *why = t->ptr[at] == '{' ? "Single '{' encountered in format string" : "Single '}' encountered in format string";
        return -1;
    }
    return -1;
}

static int64_t tt_field_next(tt_str *t, int64_t at, int line) {
    const char *why = NULL;
    int64_t field = tt_field_open(t, at, &why);
    if (field >= 0) why = tt_field_read(t, field).why;
    if (!why) return field;
    tt_raise(TT_VALUE_ERROR, why, line);
    return -1;
}

static tt_str tt_field_text(tt_str *t, int64_t at, int line) {
    (void)line;
    tt_text out = {0};
    for (;;) {
        int64_t next = tt_field_brace(t, at);
        bool doubled = tt_field_doubled(t, next);
        tt_text_put(&out, t->ptr + at, (size_t)(next - at + (doubled ? 1 : 0)));
        if (!doubled) return tt_text_str(&out);
        at = next + 2;
    }
}

static const char *tt_field_mixed(bool empty, int64_t state) {
    if (empty && state < 0) return "cannot switch from manual field specification to automatic field numbering";
    if (!empty && state > 0) return "cannot switch from automatic field numbering to manual field specification";
    return NULL;
}

static int64_t tt_field_slot(tt_str *t, int64_t field, int64_t state, int64_t count, int line) {
    tt_field f = tt_field_read(t, field);
    int64_t i = field, n = -1;
    bool empty = f.root_end == field;
    if (!empty && !tt_spec_number(t, &i, &n, line)) return 0;
    if (!empty && (n < 0 || i != f.root_end)) return -1;
    const char *why = tt_field_mixed(empty, state);
    if (!why && count < 0) why = "Format string contains positional fields";
    if (why) {
        tt_raise(TT_VALUE_ERROR, why, line);
        return 0;
    }
    if (empty) n = state;
    if (n < count) return n;
    char msg[96];
    snprintf(msg, sizeof msg, "Replacement index %lld out of range for positional args tuple", (long long)n);
    tt_raise(TT_INDEX_ERROR, msg, line);
    return 0;
}

static int64_t tt_field_state(tt_str *t, int64_t field, int64_t state, int line) {
    (void)line;
    int64_t end = tt_field_read(t, field).root_end, i = field, w = 0;
    if (end == field) return state + 1;
    while (i < end && tt_decimal(tt_char_at(t, i, &w)) >= 0) i += w;
    return i == end ? -1 : state;
}

static int64_t tt_fields_counted(tt_str *t, int64_t state, int line) {
    const char *why = NULL;
    int64_t at = tt_field_open(t, 0, &why);
    while (at >= 0) {
        state = tt_field_state(t, at, state, line);
        int64_t end = tt_field_read(t, at).end;
        at = end ? tt_field_open(t, end, &why) : -1;
    }
    return state;
}

static tt_str tt_field_name(tt_str *t, int64_t field, int line) {
    (void)line;
    return tt_str_new(t->ptr + field, tt_field_read(t, field).root_end - field);
}

static int64_t tt_field_how(tt_str *t, int64_t field, int line) {
    tt_field f = tt_field_read(t, field);
    if (f.root_end < f.name_end) {
        tt_raise(TT_VALUE_ERROR, "typethon reads `{0.name}` and `{0[key]}` only in a template written at the call", line);
        return 0;
    }
    if (!f.conversion || tt_spec_is(f.conversion, "rsa")) return f.conversion;
    char name[16], msg[64];
    if (f.conversion > 32 && f.conversion < 127) tt_spec_char(name, f.conversion);
    else snprintf(name, sizeof name, "\\x%x", (unsigned)f.conversion);
    snprintf(msg, sizeof msg, "Unknown conversion specifier %s", name);
    tt_raise(TT_VALUE_ERROR, msg, line);
    return 0;
}

static tt_str tt_field_spec(tt_str *t, int64_t field, int line) {
    (void)line;
    tt_field f = tt_field_read(t, field);
    return tt_str_new(t->ptr + f.spec, f.spec_end - f.spec);
}

static bool tt_field_nested(tt_str *t, int64_t field, int64_t depth, int line) {
    bool nested = tt_field_read(t, field).nested;
    if (nested && depth > 0) tt_raise(TT_VALUE_ERROR, "Max string recursion exceeded", line);
    return nested;
}

static int64_t tt_field_end(tt_str *t, int64_t field, int line) {
    (void)line;
    return tt_field_read(t, field).end;
}

typedef struct {
    const char *why;
    int64_t key, key_end, width, prec, kind_at, end;
    uint32_t kind;
    char stage;
    bool left, plus, space, alt, zero, any_width, any_prec;
} tt_percent;

static int64_t tt_percent_close(tt_str *t, int64_t i) {
    for (int64_t depth = 1; i < t->len; i++) {
        if (t->ptr[i] == '(') depth++;
        if (t->ptr[i] == ')' && --depth == 0) return i;
    }
    return -1;
}

static int64_t tt_percent_flags(tt_percent *f, tt_str *t, int64_t i) {
    for (; tt_spec_at(t, i, "-+ #0"); i++) {
        char c = t->ptr[i];
        if (c == '-') f->left = true;
        if (c == '+') f->plus = true;
        if (c == ' ') f->space = true;
        if (c == '#') f->alt = true;
        if (c == '0') f->zero = true;
    }
    return i;
}

static int64_t tt_percent_size(tt_str *t, int64_t i, int64_t most, int64_t *out) {
    *out = 0;
    for (; i < t->len && tt_isdigit((unsigned char)t->ptr[i]); i++) {
        int64_t digit = t->ptr[i] - '0';
        if (*out > (most - digit) / 10) return -1;
        *out = *out * 10 + digit;
    }
    return i;
}

static tt_percent tt_percent_broken(tt_percent f, char stage, const char *why) {
    f.stage = stage;
    f.why = why;
    return f;
}

static tt_percent tt_percent_read(tt_str *t, int64_t i) {
    tt_percent f = {.prec = -1};
    if (i < t->len && t->ptr[i] == '(') {
        f.key = i + 1;
        f.key_end = tt_percent_close(t, i + 1);
        if (f.key_end < 0) return tt_percent_broken(f, 'k', "incomplete format key");
        i = f.key_end + 1;
    }
    i = tt_percent_flags(&f, t, i);
    f.any_width = tt_spec_takes(t, &i, "*");
    if (!f.any_width) i = tt_percent_size(t, i, INT64_MAX, &f.width);
    if (i < 0) return tt_percent_broken(f, 'w', "width too big");
    if (tt_spec_takes(t, &i, ".")) {
        f.any_prec = tt_spec_takes(t, &i, "*");
        if (!f.any_prec) i = tt_percent_size(t, i, INT32_MAX, &f.prec);
        if (i < 0) return tt_percent_broken(f, 'p', "precision too big");
    }
    tt_spec_takes(t, &i, "hlL");
    if (i >= t->len) return tt_percent_broken(f, 'e', "incomplete format");
    int64_t w = 0;
    f.kind = tt_char_at(t, i, &w);
    f.kind_at = i;
    f.end = i + w;
    return f;
}

static bool tt_percent_fails(tt_percent *f, char stage, int line) {
    if (!f->why || f->stage != stage) return false;
    tt_raise(TT_VALUE_ERROR, f->why, line);
    return true;
}

static int64_t tt_percent_next(tt_str *t, int64_t at, int line) {
    (void)line;
    while (at < t->len && t->ptr[at] != '%') at++;
    return at < t->len ? at + 1 : -1;
}

static tt_str tt_percent_text(tt_str *t, int64_t at, int line) {
    int64_t next = tt_percent_next(t, at, line);
    return tt_str_new(t->ptr + at, (next < 0 ? t->len : next - 1) - at);
}

static bool tt_percent_keyed(tt_str *t, int64_t at, tt_str *refusal, int line) {
    bool keyed = at < t->len && t->ptr[at] == '(';
    if (keyed && refusal->len) tt_raise_str(TT_TYPE_ERROR, *refusal, line);
    return keyed;
}

static tt_str tt_percent_key(tt_str *t, int64_t at, int line) {
    tt_percent f = tt_percent_read(t, at);
    if (tt_percent_fails(&f, 'k', line)) return tt_no_str();
    return tt_str_new(t->ptr + f.key, f.key_end - f.key);
}

static int64_t tt_percent_width(tt_str *t, int64_t at, int line) {
    tt_percent f = tt_percent_read(t, at);
    return tt_percent_fails(&f, 'w', line) ? 0 : f.width;
}

static int64_t tt_percent_prec(tt_str *t, int64_t at, int line) {
    tt_percent f = tt_percent_read(t, at);
    return tt_percent_fails(&f, 'p', line) ? 0 : f.prec;
}

static bool tt_percent_starred(tt_str *t, int64_t at, bool second, int line) {
    (void)line;
    tt_percent f = tt_percent_read(t, at);
    return second ? f.any_prec : f.any_width;
}

static int64_t tt_percent_star(int64_t n, int line) {
    if (n < INT32_MIN || n > INT32_MAX) tt_raise(TT_OVERFLOW_ERROR, TT_NOT_C_INT, line);
    return n < 0 ? 0 : n;
}

static int64_t tt_percent_kind(tt_str *t, int64_t at, int line) {
    tt_percent f = tt_percent_read(t, at);
    return tt_percent_fails(&f, 'e', line) ? 0 : f.kind;
}

static int64_t tt_percent_known(tt_str *t, int64_t at, int line) {
    tt_percent f = tt_percent_read(t, at);
    if (tt_spec_is(f.kind, "sracdiuoxXeEfFgG")) return f.kind;
    char msg[96], shown = f.kind >= 31 && f.kind <= 126 ? (char)f.kind : '?';
    long long index = (long long)tt_count_chars(t->ptr, f.kind_at);
    snprintf(msg, sizeof msg, "unsupported format character '%c' (0x%x) at index %lld", shown, (unsigned)f.kind, index);
    tt_raise(TT_VALUE_ERROR, msg, line);
    return 0;
}

static bool tt_percent_alt(tt_str *t, int64_t at, int line) {
    (void)line;
    return tt_percent_read(t, at).alt;
}

static int64_t tt_percent_end(tt_str *t, int64_t at, int line) {
    (void)line;
    return tt_percent_read(t, at).end;
}

static void tt_percent_wants(char head[80], int64_t kind) {
    char letter = (char)kind;
    const char *wanted = tt_spec_is((uint32_t)kind, "diu") ? "a real number" : "an integer";
    if (letter == '*') snprintf(head, 80, "* wants int");
    else if (letter == 'c' && TT_PYTHON >= 314) snprintf(head, 80, "%%c requires an int or a unicode character, not ");
    else if (letter == 'c') snprintf(head, 80, "%%c requires int or char");
    else if (tt_spec_is((uint32_t)kind, "eEfFgG")) snprintf(head, 80, "must be real number, not ");
    else snprintf(head, 80, "%%%c format: %s is required, not ", letter, wanted);
}

static tt_str tt_percent_other(tt_str *name, int64_t kind, int line) {
    char head[80];
    tt_percent_wants(head, kind);
    size_t n = strlen(head);
    tt_text why = {0};
    tt_text_put(&why, head, n);
    if (head[n - 1] == ' ') tt_text_put(&why, name->ptr, (size_t)name->len);
    tt_str msg = tt_text_str(&why);
    tt_raise_str(TT_TYPE_ERROR, msg, line);
    tt_drop_str(&msg);
    return tt_no_str();
}

static tt_str tt_percent_unfit(const char *type, int64_t kind, int line) {
    tt_str name = tt_ascii_view(type, (int64_t)strlen(type));
    return tt_percent_other(&name, kind, line);
}

static tt_str tt_percent_real(double v, int64_t kind, int64_t prec, bool alt, int line) {
    if (!tt_spec_is((uint32_t)kind, "eEfFgG")) return tt_percent_unfit("float", kind, line);
    if (prec > INT32_MAX - 1024) return tt_spec_refused("precision too big", line);
    return tt_fmt_float(v, (char)kind, prec, '-', alt, 0);
}

static tt_str tt_percent_int(int64_t v, int64_t kind, int64_t prec, bool alt, int line) {
    if (tt_spec_is((uint32_t)kind, "eEfFgG")) return tt_percent_real((double)v, kind, prec, alt, line);
    if (kind == 'c') return tt_fmt_int(v, 'c', '-', false, 0, line);
    if (prec > INT32_MAX - 3) {
        tt_raise(TT_OVERFLOW_ERROR, "precision too large", line);
        return tt_no_str();
    }
    bool based = tt_spec_is((uint32_t)kind, "oxX");
    tt_str s = tt_fmt_int(v, based ? (char)kind : 'd', '-', alt && based, 0, line);
    int64_t k = (v < 0 ? 1 : 0) + (alt && based ? 2 : 0), more = prec - (s.len - k);
    return more > 0 ? tt_pad_around(s, "0", 1, k, more, more, line) : s;
}

static tt_str tt_percent_char(tt_str *text, int64_t kind, int line) {
    if (kind == 'c' && tt_str_len(text) == 1) return tt_copy_str(text);
    if (kind == 'c' && TT_PYTHON >= 314) {
        char msg[112];
        long long n = (long long)tt_str_len(text);
        snprintf(msg, sizeof msg, "%%c requires an int or a unicode character, not a string of length %lld", n);
        tt_raise(TT_TYPE_ERROR, msg, line);
        return tt_no_str();
    }
    return tt_percent_unfit("str", kind, line);
}

static tt_str tt_percent_laid(tt_str *text, tt_str *t, int64_t at, int64_t width, int64_t prec, int line) {
    tt_percent f = tt_percent_read(t, at);
    tt_str s = tt_copy_str(text);
    bool number = !tt_spec_is(f.kind, "srac"), left = f.left || width < 0;
    if (!number && f.kind != 'c') s = tt_fmt_cut(s, prec);
    if (number && (f.plus || f.space) && s.ptr[0] != '-') s = tt_pad_around(s, f.plus ? "+" : " ", 1, 0, 1, 1, line);
    if (tt_unwinding) return s;
    int64_t room = width == INT64_MIN ? INT64_MAX : width < 0 ? -width : width;
    int64_t pad = room - tt_str_len(&s), k = 0;
    if (pad <= 0) return s;
    bool zeros = number && f.zero && !left;
    if (zeros && (s.ptr[0] == '-' || s.ptr[0] == '+' || s.ptr[0] == ' ')) k = 1;
    if (zeros && f.alt && tt_spec_is(f.kind, "oxX")) k += 2;
    return tt_pad_around(s, zeros ? "0" : " ", 1, k, left ? 0 : pad, pad, line);
}
