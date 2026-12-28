typedef struct {
    const char *fill;
    int64_t fill_len, width, prec;
    uint32_t type;
    char align, sign, sep;
    bool alt, no_neg_zero;
} tt_spec;

static bool tt_spec_fails(const char *msg, int line) {
    tt_raise(TT_VALUE_ERROR, msg, line);
    return false;
}

static tt_str tt_spec_refused(const char *msg, int line) {
    tt_raise(TT_VALUE_ERROR, msg, line);
    return tt_no_str();
}

static bool tt_spec_is(uint32_t c, const char *set) { return c && c < 128 && strchr(set, (int)c); }

static bool tt_spec_at(tt_str *text, int64_t at, const char *set) {
    return at < text->len && tt_spec_is((unsigned char)text->ptr[at], set);
}

static bool tt_spec_takes(tt_str *text, int64_t *at, const char *set) {
    if (!tt_spec_at(text, *at, set)) return false;
    ++*at;
    return true;
}

static void tt_spec_char(char out[16], uint32_t c) {
    if (c > 32 && c < 128) snprintf(out, 16, "%c", (int)c);
    else snprintf(out, 16, "\\x%x", (unsigned)c);
}

static tt_str tt_spec_unknown(tt_spec *f, const char *kind, int line) {
    char name[16], msg[96];
    tt_spec_char(name, f->type);
    snprintf(msg, sizeof msg, "Unknown format code '%s' for object of type '%s'", name, kind);
    return tt_spec_refused(msg, line);
}

static bool tt_spec_invalid(tt_str *text, const char *kind, int line) {
    tt_text why = {0};
    tt_text *was = tt_capture(&why);
    tt_out_text("Invalid format specifier '");
    tt_out_put(text->ptr, (size_t)text->len);
    tt_out_text("' for object of type '");
    tt_out_text(kind);
    tt_out_char('\'');
    tt_capture(was);
    tt_str msg = tt_text_str(&why);
    tt_raise_str(TT_VALUE_ERROR, msg, line);
    tt_drop_str(&msg);
    return false;
}

static bool tt_spec_number(tt_str *text, int64_t *at, int64_t *out, int line) {
    int64_t from = *at, n = 0, w = 0;
    for (int digit; *at < text->len; *at += w) {
        digit = tt_decimal(tt_char_at(text, *at, &w));
        if (digit < 0) break;
        if (__builtin_mul_overflow(n, 10, &n) || __builtin_add_overflow(n, digit, &n))
            return tt_spec_fails("Too many decimal digits in format string", line);
    }
    *out = *at == from ? -1 : n;
    return true;
}

static int64_t tt_spec_aligned(tt_spec *f, tt_str *text) {
    int64_t w = 0;
    if (text->len) tt_char_at(text, 0, &w);
    if (w && tt_spec_at(text, w, "<>=^")) {
        f->fill = text->ptr;
        f->fill_len = w;
        f->align = text->ptr[w];
        return w + 1;
    }
    if (!tt_spec_at(text, 0, "<>=^")) return 0;
    f->align = text->ptr[0];
    return 1;
}

static bool tt_spec_grouped(tt_spec *f, tt_str *text, int64_t *at, int line) {
    if (tt_spec_takes(text, at, ",")) f->sep = ',';
    if (!tt_spec_takes(text, at, "_")) return true;
    if (f->sep || tt_spec_at(text, *at, ",")) return tt_spec_fails("Cannot specify both ',' and '_'.", line);
    f->sep = '_';
    return true;
}

static bool tt_spec_sized(tt_spec *f, tt_str *text, int64_t *at, int line) {
    if (!f->fill && tt_spec_takes(text, at, "0")) {
        f->fill = "0";
        f->fill_len = 1;
        if (!f->align && f->type != 's') f->align = '=';
    }
    if (!tt_spec_number(text, at, &f->width, line) || !tt_spec_grouped(f, text, at, line)) return false;
    if (!tt_spec_takes(text, at, ".")) return true;
    if (!tt_spec_number(text, at, &f->prec, line)) return false;
    return f->prec >= 0 || tt_spec_fails("Format specifier missing precision", line);
}

static bool tt_spec_separates(tt_spec *f, int line) {
    if (!f->sep || !f->type || tt_spec_is(f->type, f->sep == '_' ? "defgEFG%boxX" : "defgEFG%")) return true;
    char name[16], msg[64];
    tt_spec_char(name, f->type);
    snprintf(msg, sizeof msg, "Cannot specify '%c' with '%s'.", f->sep, name);
    return tt_spec_fails(msg, line);
}

static bool tt_spec_read(tt_spec *f, tt_str *text, const char *kind, uint32_t type, int line) {
    *f = (tt_spec){.prec = -1, .type = type};
    int64_t at = tt_spec_aligned(f, text), w = 0;
    if (tt_spec_at(text, at, "+- ")) f->sign = text->ptr[at++];
    f->no_neg_zero = tt_spec_takes(text, &at, "z");
    f->alt = tt_spec_takes(text, &at, "#");
    if (!tt_spec_sized(f, text, &at, line)) return false;
    if (!f->align) f->align = type == 's' ? '<' : '>';
    if (!f->fill) {
        f->fill = " ";
        f->fill_len = 1;
    }
    if (at < text->len) f->type = tt_char_at(text, at, &w);
    return at + w < text->len ? tt_spec_invalid(text, kind, line) : tt_spec_separates(f, line);
}

static tt_str tt_spec_padded(tt_spec *f, tt_str s, int line) {
    return tt_unwinding ? s : tt_fmt_pad(s, f->fill, f->fill_len, f->align, f->width, line);
}

static int64_t tt_spec_zeros(int64_t room, int64_t digits, int every) {
    int64_t wanted = room - (room - 1) / (every + 1);
    return digits && room > 0 && wanted > digits ? wanted - digits : 0;
}

static tt_str tt_spec_laid_out(tt_spec *f, tt_str s, int every, int line) {
    if (f->sep) {
        int64_t e = 0, b = tt_fmt_digits(&s, every, &e);
        if (f->align == '=' && f->fill[0] == '0') {
            int64_t more = tt_spec_zeros(f->width - (s.len - (e - b)), e - b, every);
            if (more) s = tt_pad_around(s, "0", 1, b, more, more, line);
            if (tt_unwinding) return s;
            e += more;
        }
        s = tt_fmt_spread(s, f->sep, every, b, e);
    }
    return tt_spec_padded(f, s, line);
}

static bool tt_spec_all_zeros(tt_str *s) {
    for (int64_t i = 0; i < s->len; i++)
        if (s->ptr[i] >= '1' && s->ptr[i] <= '9') return false;
    return true;
}

static tt_str tt_spec_real(tt_spec *f, double v, int line) {
    if (f->prec > INT32_MAX - 1024) return tt_spec_refused("precision too big", line);
    char type = f->type == 'n' ? 'g' : (char)f->type, sign = f->sign ? f->sign : '-';
    tt_str s = tt_fmt_float(v, type, f->prec, sign, f->alt, 0);
    if (f->no_neg_zero && signbit(v) && isfinite(v) && tt_spec_all_zeros(&s)) {
        tt_drop_str(&s);
        s = tt_fmt_float(0.0, type, f->prec, sign, f->alt, 0);
    }
    return tt_spec_laid_out(f, s, 3, line);
}

static tt_str tt_spec_code_point(tt_spec *f, int64_t v, int line) {
    if (f->sign) return tt_spec_refused("Sign not allowed with integer format specifier 'c'", line);
    if (f->alt) return tt_spec_refused("Alternate form (#) not allowed with integer format specifier 'c'", line);
    if (f->align == '=') f->align = '>';
    return tt_spec_padded(f, tt_fmt_int(v, 'c', '-', false, 0, line), line);
}

static tt_str tt_spec_whole(int64_t v, tt_str *text, const char *kind, int line) {
    tt_spec f;
    if (!tt_spec_read(&f, text, kind, 'd', line)) return tt_no_str();
    if (tt_spec_is(f.type, "eEfFgG%")) return tt_spec_real(&f, (double)v, line);
    if (!tt_spec_is(f.type, "bcdnoxX")) return tt_spec_unknown(&f, kind, line);
    if (f.prec >= 0) return tt_spec_refused("Precision not allowed in integer format specifier", line);
    if (f.no_neg_zero)
        return tt_spec_refused("Negative zero coercion (z) not allowed in integer format specifier", line);
    if (f.type == 'c') return tt_spec_code_point(&f, v, line);
    tt_str s = tt_fmt_int(v, f.type == 'n' ? 'd' : (char)f.type, f.sign ? f.sign : '-', f.alt, 0, line);
    return tt_spec_laid_out(&f, s, tt_spec_is(f.type, "boxX") ? 4 : 3, line);
}

static tt_str tt_spec_int(int64_t v, tt_str *text, int line) {
    return text->len ? tt_spec_whole(v, text, "int", line) : tt_str_from_int(v);
}

static tt_str tt_spec_bool(bool v, tt_str *text, int line) {
    return text->len ? tt_spec_whole(v, text, "bool", line) : tt_str_from_bool(v);
}

static tt_str tt_spec_float(double v, tt_str *text, int line) {
    if (!text->len) return tt_str_from_float(v);
    tt_spec f;
    if (!tt_spec_read(&f, text, "float", 0, line)) return tt_no_str();
    if (f.type && !tt_spec_is(f.type, "eEfFgGn%")) return tt_spec_unknown(&f, "float", line);
    return tt_spec_real(&f, v, line);
}

static const char *tt_spec_not_for_str(tt_spec *f) {
    if (f->sign == ' ') return "Space not allowed in string format specifier";
    if (f->sign) return "Sign not allowed in string format specifier";
    if (f->no_neg_zero) return "Negative zero coercion (z) not allowed in string format specifier";
    if (f->alt) return "Alternate form (#) not allowed in string format specifier";
    return f->align == '=' ? "'=' alignment not allowed in string format specifier" : NULL;
}

static tt_str tt_spec_str(tt_str *v, tt_str *text, int line) {
    if (!text->len) return tt_copy_str(v);
    tt_spec f;
    if (!tt_spec_read(&f, text, "str", 's', line)) return tt_no_str();
    if (f.type != 's') return tt_spec_unknown(&f, "str", line);
    const char *why = tt_spec_not_for_str(&f);
    if (why) return tt_spec_refused(why, line);
    return tt_spec_padded(&f, tt_fmt_cut(tt_copy_str(v), f.prec), line);
}
