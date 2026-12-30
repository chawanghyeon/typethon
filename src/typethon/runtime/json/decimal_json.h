typedef struct {
    const char *text, *number;
} tt_dec_bound_text;

typedef struct {
    tt_dec_bound_text gt, ge, lt, le, multiple;
    int64_t digits, places;
} tt_dec_cons;

static bool tt_dec_limit_fail(
    tt_errors *e, const tt_loc *loc, tt_json *input, const char *type, const char *key, int64_t n, const char *what
) {
    char msg[200], ctx[64];
    snprintf(msg, sizeof msg, "Decimal input should have no more than %lld %s", (long long)n, what);
    snprintf(ctx, sizeof ctx, "{\"%s\":%lld}", key, (long long)n);
    return tt_nat_fail(e, type, loc, input, msg, ctx);
}

static bool tt_dec_limits(
    const tt_Decimal *d, int64_t max_digits, int64_t places, tt_errors *e, const tt_loc *loc, tt_json *input
) {
    int64_t digits, decimals;
    char what[96];
    if (max_digits < 0 && places < 0) return true;
    tt_dec_shape(d, &digits, &decimals);
    if (max_digits >= 0 && digits > max_digits) {
        snprintf(what, sizeof what, "digit%s in total", max_digits == 1 ? "" : "s");
        return tt_dec_limit_fail(e, loc, input, "decimal_max_digits", "max_digits", max_digits, what);
    }
    if (places >= 0 && decimals > places) {
        snprintf(what, sizeof what, "decimal place%s", places == 1 ? "" : "s");
        return tt_dec_limit_fail(e, loc, input, "decimal_max_places", "decimal_places", places, what);
    }
    int64_t whole = digits > decimals ? digits - decimals : 0;
    int64_t room = max_digits > places ? max_digits - places : 0;
    if (max_digits >= 0 && places >= 0 && whole > room) {
        snprintf(what, sizeof what, "digit%s before the decimal point", room == 1 ? "" : "s");
        return tt_dec_limit_fail(e, loc, input, "decimal_whole_digits", "whole_digits", room, what);
    }
    return true;
}

static bool tt_dec_bound_fail(
    tt_errors *e, const tt_loc *loc, tt_json *input, const char *type, const char *words, const char *key,
    const tt_dec_bound_text *b
) {
    char ctx[1024];
    if (TT_ERROR_DETAILS && e->json_mode) snprintf(ctx, sizeof ctx, "{\"%s\":@[\"Decimal('%s')\",\"%s\"]}", key, b->text, b->text);
    else snprintf(ctx, sizeof ctx, "{\"%s\":%s}", key, b->number);
    tt_errors_addf(e, type, loc, input, ctx, "Input should be %s %s", words, b->text);
    return false;
}

static tt_Decimal tt_dec_bound(const char *digits) {
    tt_str text = tt_str_view(digits, (int64_t)strlen(digits));
    return tt_dec_from_str(&text, 0);
}

static bool tt_dec_holds(const tt_Decimal *v, const char *bound, tt_op op) {
    tt_Decimal b = tt_dec_bound(bound);
    bool holds = tt_cmp_Decimal((tt_Decimal *)v, &b, op);
    tt_drop_Decimal(&b);
    return holds;
}

static bool tt_dec_divides(const tt_Decimal *v, const char *step) {
    tt_Decimal b = tt_dec_bound(step);
    tt_Decimal r = tt_dec_mod((tt_Decimal *)v, &b, 0);
    bool whole = !tt_unwinding && tt_dec_is_zero(&r);
    if (tt_unwinding) tt_nat_quiet();
    tt_drop_Decimal(&r);
    tt_drop_Decimal(&b);
    return whole;
}

static bool tt_dec_check(
    const tt_dec_cons *c, const tt_Decimal *v, tt_json *input, tt_errors *e, const tt_loc *loc
) {
    if (!tt_dec_limits(v, c->digits, c->places, e, loc, input)) return false;
    if (c->multiple.text && !tt_dec_divides(v, c->multiple.text))
        return tt_dec_bound_fail(e, loc, input, "multiple_of", "a multiple of", "multiple_of", &c->multiple);
    if (c->le.text && !tt_dec_holds(v, c->le.text, TT_LE))
        return tt_dec_bound_fail(e, loc, input, "less_than_equal", "less than or equal to", "le", &c->le);
    if (c->lt.text && !tt_dec_holds(v, c->lt.text, TT_LT))
        return tt_dec_bound_fail(e, loc, input, "less_than", "less than", "lt", &c->lt);
    if (c->ge.text && !tt_dec_holds(v, c->ge.text, TT_GE))
        return tt_dec_bound_fail(e, loc, input, "greater_than_equal", "greater than or equal to", "ge", &c->ge);
    if (c->gt.text && !tt_dec_holds(v, c->gt.text, TT_GT))
        return tt_dec_bound_fail(e, loc, input, "greater_than", "greater than", "gt", &c->gt);
    return true;
}

static bool tt_dec_lax(tt_str *s, tt_Decimal *out, tt_errors *e, const tt_loc *loc, tt_json *input) {
    tt_Decimal d = tt_dec_from_str(s, 0);
    if (tt_unwinding) {
        tt_nat_quiet();
        return tt_nat_fail(e, "decimal_parsing", loc, input, "Input should be a valid decimal", NULL);
    }
    if (d.kind != TT_DEC_FINITE) {
        tt_drop_Decimal(&d);
        return tt_nat_fail(e, "finite_number", loc, input, "Input should be a finite number", NULL);
    }
    *out = d;
    return true;
}

#define TT_DEC_JSON_DIGITS 4300

static void tt_json_put_Decimal(tt_text *out, const tt_Decimal *v) {
    if (v->kind != TT_DEC_FINITE || v->exp < 0) {
        tt_json_put_float(out, v->kind == TT_DEC_SNAN ? NAN : tt_dec_to_float(v, 0), true);
        return;
    }
    int64_t n = tt_dec_ndigits(v);
    if (v->n != 0 && n > TT_DEC_JSON_DIGITS - v->exp) {
        tt_raise(TT_VALUE_ERROR, "Exceeds the limit (4300 digits) for integer string conversion", 0);
        return;
    }
    char *digits = tt_dec_digit_text(v, n);
    if (v->sign && v->n != 0) tt_text_put(out, "-", 1);
    tt_text_put(out, digits, (size_t)n);
    if (v->n != 0) tt_dec_zeros(out, v->exp);
    tt_free(digits);
}

static void tt_json_write_Decimal(tt_text *out, tt_Decimal *v) {
    if (tt_json_jsonable()) {
        tt_json_put_Decimal(out, v);
        return;
    }
    tt_str s = tt_dec_str(v);
    tt_text_put(out, "\"", 1);
    tt_text_put(out, s.ptr, (size_t)s.len);
    tt_text_put(out, "\"", 1);
    tt_drop_str(&s);
}

static bool tt_json_read_Decimal(tt_json *node, tt_Decimal *out, tt_errors *e, const tt_loc *loc) {
    node = tt_json_opened(node, "Decimal");
    char buf[400];
    tt_str text = tt_json_text(node);
    if (node->kind == TT_JSON_INT && !node->big) {
        *out = tt_dec_from_int(node->i);
        return true;
    }
    if (node->kind == TT_JSON_FLOAT) {
        if (e->json_mode && isfinite(node->f)) tt_v_display(buf, node->f);
        else tt_float_text(buf, node->f);
        text = tt_str_view(buf, (int64_t)strlen(buf));
    } else if (node->kind != TT_JSON_STR && node->kind != TT_JSON_INT) {
        const char *msg = "Decimal input should be an integer, float, string or Decimal object";
        return tt_nat_fail(e, "decimal_type", loc, node, msg, NULL);
    }
    return tt_dec_lax(&text, out, e, loc, node);
}

static bool tt_text_read_Decimal(tt_str *text, tt_Decimal *out, tt_errors *e, const tt_loc *loc) {
    return tt_dec_lax(text, out, e, loc, NULL);
}
