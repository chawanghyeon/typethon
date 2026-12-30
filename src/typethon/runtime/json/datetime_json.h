#define TT_DT_EXTRA "unexpected extra characters at the end of the input"
#define TT_DT_SHORT "input is too short"
#define TT_DT_MINUTES 6
#define TT_DT_NOT_DAYS "\"day\" identifier in duration not correctly formatted"

static void tt_dt_put_json(tt_text *out, const char *b, int k) {
    tt_text_put(out, "\"", 1);
    tt_text_put(out, b, (size_t)k);
    tt_text_put(out, "\"", 1);
}

static int tt_dt_zone_json(char *b, size_t n, int64_t aware, int64_t off) {
    if (!aware) return 0;
    if (!tt_json_jsonable()) off = (off + (off < 0 ? -TT_DT_US_SEC : TT_DT_US_SEC) / 2) / TT_DT_US_SEC * TT_DT_US_SEC;
    if (off == 0 && !tt_json_jsonable()) return snprintf(b, n, "Z");
    int k = tt_dt_off_text(b, off, ":");
    if (tt_json_jsonable() || k <= TT_DT_MINUTES) return k;
    b[TT_DT_MINUTES] = '\0';
    return TT_DT_MINUTES;
}

static int tt_dt_json_time(char *b, size_t n, int64_t h, int64_t mi, int64_t s, int64_t us, int64_t aware, int64_t off) {
    int k = tt_dt_clock_text(b, h, mi, s, us, us ? 4 : 2);
    return k + tt_dt_zone_json(b + k, n - (size_t)k, aware, off);
}

static int tt_dt_json_datetime(char *b, size_t n, tt_N_datetime a) {
    int k = tt_dt_text_date(b, n, (tt_N_date){a.f0, a.f1, a.f2});
    b[k++] = 'T';
    return k + tt_dt_json_time(b + k, n - (size_t)k, a.f3, a.f4, a.f5, a.f6, a.f8, a.f9);
}

static void tt_dt_put_seconds(tt_text *out, tt_N_timedelta t) {
    tt_json_put_float(out, (double)tt_dt_td_us(t) / 1e6, true);
}

static int tt_dt_json_duration(char *b, size_t n, tt_N_timedelta t) {
    tt_dt_wide us = tt_dt_td_us(t);
    int k = 0;
    if (us < 0) {
        k += snprintf(b, n, "-");
        us = -us;
    }
    int64_t days = (int64_t)(us / TT_DT_US_DAY), rest = (int64_t)(us % TT_DT_US_DAY);
    int64_t h = rest / TT_DT_US_HOUR, mi = rest / TT_DT_US_MINUTE % 60, s = rest / TT_DT_US_SEC % 60, f = rest % TT_DT_US_SEC;
    k += snprintf(b + k, n - (size_t)k, "P");
    if (days / 365) k += snprintf(b + k, n - (size_t)k, "%lldY", (long long)(days / 365));
    if (days % 365) k += snprintf(b + k, n - (size_t)k, "%lldD", (long long)(days % 365));
    if (rest == 0 && days == 0) k += snprintf(b + k, n - (size_t)k, "T0S");
    if (rest == 0) return k;
    k += snprintf(b + k, n - (size_t)k, "T");
    if (h) k += snprintf(b + k, n - (size_t)k, "%lldH", (long long)h);
    if (mi) k += snprintf(b + k, n - (size_t)k, "%lldM", (long long)mi);
    if (s || f) k += snprintf(b + k, n - (size_t)k, "%lld", (long long)s);
    if (f) {
        k += snprintf(b + k, n - (size_t)k, ".%06lld", (long long)f);
        while (b[k - 1] == '0') k--;
    }
    if (s || f) k += snprintf(b + k, n - (size_t)k, "S");
    return k;
}

static const char *tt_dt_sp_num(const char *s, int64_t n, int64_t at, int count, int64_t *out, const char *bad) {
    int64_t v = 0;
    for (int i = 0; i < count; i++) {
        if (at + i >= n || s[at + i] < '0' || s[at + i] > '9') return bad;
        v = v * 10 + (s[at + i] - '0');
    }
    *out = v;
    return NULL;
}

static const char *tt_dt_sp_sep(const char *s, int64_t n, int64_t at, char want, const char *bad) {
    return at < n && s[at] == want ? NULL : bad;
}

static int64_t tt_dt_fraction(const char *s, int64_t n, int64_t *pos, int64_t *micro) {
    int64_t k = 0, f = 0;
    for ((*pos)++; *pos < n && s[*pos] >= '0' && s[*pos] <= '9'; (*pos)++, k++)
        if (k < 6) f = f * 10 + (s[*pos] - '0');
    for (int64_t i = k; i < 6; i++) f *= 10;
    *micro = f;
    return k;
}

static const char *tt_dt_day(const char *s, int64_t n, tt_dt_parts *r) {
    if (n < 10) return TT_DT_SHORT;
    const char *why = tt_dt_sp_num(s, n, 0, 4, &r->year, "invalid character in year");
    if (!why) why = tt_dt_sp_sep(s, n, 4, '-', "invalid date separator, expected `-`");
    if (!why) why = tt_dt_sp_num(s, n, 5, 2, &r->month, "invalid character in month");
    if (!why) why = tt_dt_sp_sep(s, n, 7, '-', "invalid date separator, expected `-`");
    if (!why) why = tt_dt_sp_num(s, n, 8, 2, &r->day, "invalid character in day");
    if (why) return why;
    if (r->month < 1 || r->month > 12) return "month value is outside expected range of 1-12";
    if (r->day < 1 || r->day > tt_dt_days_in(r->year, r->month)) return "day value is outside expected range";
    return NULL;
}

static const char *tt_dt_sp_date(const char *s, int64_t n, tt_dt_parts *r) {
    const char *why = tt_dt_day(s, n, r);
    if (why) return why;
    return n > 10 ? TT_DT_EXTRA : NULL;
}

static const char *tt_dt_ends(int64_t at, int64_t n) { return at == n ? NULL : TT_DT_EXTRA; }

static const char *tt_dt_sp_zone(const char *s, int64_t n, int64_t at, tt_dt_parts *r) {
    int64_t hh = 0, mm = 0, pos = at + 1;
    if (s[at] == 'Z' || s[at] == 'z') {
        r->aware = 1;
        r->off = 0;
        return tt_dt_ends(pos, n);
    }
    bool dash = n - at >= 3 && memcmp(s + at, "\xe2\x88\x92", 3) == 0, minus = dash || s[at] == '-';
    if (!minus && s[at] != '+') return "invalid timezone sign";
    if (dash) pos = at + 3;
    const char *why = tt_dt_sp_num(s, n, pos, 2, &hh, "invalid timezone hour");
    if (why) return why;
    pos += 2;
    if (pos < n && s[pos] == ':') pos++;
    why = tt_dt_sp_num(s, n, pos, 2, &mm, "invalid timezone minute");
    if (why) return why;
    pos += 2;
    if (mm > 59) return "timezone minute value is outside expected range of 0-59";
    if (hh > 23) return "timezone offset must be less than 24 hours";
    r->aware = 1;
    r->off = (hh * 3600 + mm * 60) * TT_DT_US_SEC * (minus ? -1 : 1);
    return tt_dt_ends(pos, n);
}

static const char *tt_dt_sp_after(const char *s, int64_t n, int64_t at, int64_t *end, bool day, tt_dt_parts *r) {
    const char *why = tt_dt_sp_sep(s, n, at, ':', "invalid time separator, expected `:`");
    if (!why) why = tt_dt_sp_num(s, n, at + 1, 2, &r->minute, "invalid character in minute");
    if (why) return why;
    if (day && r->hour > 23) return "hour value is outside expected range of 0-23";
    if (r->minute > 59) return "minute value is outside expected range of 0-59";
    *end = at + 3;
    if (*end >= n || s[*end] != ':') return NULL;
    why = tt_dt_sp_num(s, n, at + 4, 2, &r->second, "invalid character in second");
    if (why) return why;
    if (r->second > 59) return "second value is outside expected range of 0-59";
    *end = at + 6;
    bool dotted = *end < n && (s[*end] == '.' || s[*end] == ',');
    return dotted && tt_dt_fraction(s, n, end, &r->us) == 0 ? "second fraction digits missing after `.`" : NULL;
}

static const char *tt_dt_sp_clock_at(const char *s, int64_t n, int64_t at, tt_dt_parts *r) {
    if (n - at < 5) return TT_DT_SHORT;
    const char *why = tt_dt_sp_num(s, n, at, 2, &r->hour, "invalid character in hour");
    if (why) return why;
    why = tt_dt_sp_after(s, n, at + 2, &at, true, r);
    if (why || at == n) return why;
    return tt_dt_sp_zone(s, n, at, r);
}

static const char *tt_dt_sp_time(const char *s, int64_t n, tt_dt_parts *r) { return tt_dt_sp_clock_at(s, n, 0, r); }

static bool tt_dt_sp_number(const char *s, int64_t n, double *out) {
    int64_t i = n > 0 && (s[0] == '-' || s[0] == '+');
    int64_t digits = 0;
    for (; i < n && s[i] >= '0' && s[i] <= '9'; i++) digits++;
    if (i < n && s[i] == '.') {
        for (i++; i < n && s[i] >= '0' && s[i] <= '9'; i++) digits++;
    }
    if (i != n || digits == 0 || n > 60) return false;
    char b[64];
    memcpy(b, s, (size_t)n);
    b[n] = '\0';
    *out = tt_text_float(b);
    return true;
}

static const char *tt_dt_sp_stamp(double x, tt_dt_parts *r) {
    double secs = fabs(x) > 20000000000.0 ? floor(x / 1000.0) : floor(x);
    double rest = (fabs(x) > 20000000000.0 ? x / 1000.0 : x) - secs;
    int64_t micro = (int64_t)rint(rest * 1e6);
    if (micro >= 1000000) {
        micro -= 1000000;
        secs += 1.0;
    }
    if (secs < -62167219200.0) return "dates before 0000 are not supported as unix timestamps";
    if (secs > 253402300799.0) return "dates after 9999 are not supported as unix timestamps";
    int64_t whole = (int64_t)secs, days = tt_floordiv(whole, 86400), tod = tt_mod(whole, 86400);
    tt_dt_ord2ymd(days + TT_DT_EPOCH_ORD, &r->year, &r->month, &r->day);
    r->hour = tod / 3600;
    r->minute = tod / 60 % 60;
    r->second = tod % 60;
    r->us = micro;
    r->aware = 1;
    r->off = 0;
    return NULL;
}

static const char *tt_dt_sp_datetime(const char *s, int64_t n, tt_dt_parts *r) {
    double x;
    const char *why = tt_dt_day(s, n, r);
    if (!why) {
        why = tt_dt_sp_sep(s, n, 10, 'T', "invalid datetime separator, expected `T`, `t`, `_` or space");
        if (why && n > 10 && (s[10] == 't' || s[10] == '_' || s[10] == ' ')) why = NULL;
        if (!why) why = tt_dt_sp_clock_at(s, n, 11, r);
    }
    if (why && tt_dt_sp_number(s, n, &x)) return tt_dt_sp_stamp(x, r);
    return why;
}

static bool tt_dt_sp_midnight(const tt_dt_parts *r) { return r->hour == 0 && r->minute == 0 && r->second == 0 && r->us == 0; }

static tt_N_date tt_dt_date_of(const tt_dt_parts *r) { return (tt_N_date){r->year, r->month, r->day}; }

static bool tt_dt_letter(const char *s, int64_t n, int64_t *at, char letter) {
    if (*at >= n || tt_tolower((unsigned char)s[*at]) != letter) return false;
    ++*at;
    return true;
}

static const char *tt_dt_sp_count(const char *s, int64_t n, int64_t *at, int64_t *out) {
    int64_t start = *at, v = 0;
    for (; *at < n && tt_isdigit((unsigned char)s[*at]); ++*at) {
        v = v * 10 + (s[*at] - '0');
        if (v > UINT32_MAX) return "a numeric value in the duration is too large";
    }
    *out = v;
    return *at == start ? "invalid digit in duration" : NULL;
}

static int64_t tt_dt_unit(char unit, bool time) {
    if (time) return unit == 'H' ? TT_DT_US_HOUR : unit == 'M' ? TT_DT_US_MINUTE : unit == 'S' ? TT_DT_US_SEC : 0;
    int64_t days = unit == 'Y' ? 365 : unit == 'M' ? 30 : unit == 'W' ? 7 : unit == 'D';
    return days * TT_DT_US_DAY;
}

static double tt_dt_share(const char *s, int64_t n, int64_t *pos) {
    double part = 0, tens = 1;
    for (++*pos; *pos < n && tt_isdigit((unsigned char)s[*pos]); ++*pos) {
        part = part * 10 + (s[*pos] - '0');
        tens *= 10;
    }
    return isfinite(tens) ? part / tens : 0;
}

static tt_dt_wide tt_dt_scaled(double share, int64_t scale) {
    double secs = share * (double)(scale / TT_DT_US_SEC), full = trunc(secs);
    return (tt_dt_wide)full * TT_DT_US_SEC + (tt_dt_wide)round((secs - full) * 1e6);
}

static const char *tt_dt_sp_period(const char *s, int64_t n, int64_t pos, tt_dt_wide *total) {
    bool time = false, dotted = false;
    for (; pos < n; pos++) {
        if (s[pos] == 'T') {
            if (time) return "`t` character repeated in duration";
            time = true;
            continue;
        }
        int64_t whole;
        double share = 0;
        const char *why = tt_dt_sp_count(s, n, &pos, &whole);
        if (why) return why;
        if (dotted) return "quantity fraction invalid in duration";
        dotted = pos < n && (s[pos] == '.' || s[pos] == ',');
        if (dotted) share = tt_dt_share(s, n, &pos);
        int64_t scale = pos < n ? tt_dt_unit(s[pos], time) : 0;
        if (scale == 0) return time ? "quantity invalid in time part of duration" : "quantity invalid in date part of duration";
        *total += (tt_dt_wide)whole * scale + tt_dt_scaled(share, scale);
    }
    return pos < 3 ? TT_DT_SHORT : NULL;
}

static const char *tt_dt_sp_hours(const char *s, int64_t n, int64_t at, bool days, tt_dt_wide *total) {
    tt_dt_parts r = {0};
    int64_t start = at;
    if (n - at < 5) return TT_DT_SHORT;
    for (; at < n && s[at] != ':'; at++) {
        if (!tt_isdigit((unsigned char)s[at])) return "invalid character in hour";
        if (r.hour <= UINT32_MAX) r.hour = r.hour * 10 + (s[at] - '0');
    }
    if (at == n || at == start) return "invalid character in hour";
    if (r.hour > (days ? 23 : UINT32_MAX)) return "durations may not exceed 999,999,999 hours";
    const char *why = tt_dt_sp_after(s, n, at, &at, false, &r);
    if (why) return why;
    *total += (tt_dt_wide)(r.hour * 3600 + r.minute * 60 + r.second) * TT_DT_US_SEC + r.us;
    return tt_dt_ends(at, n);
}

static const char *tt_dt_sp_days(const char *s, int64_t n, int64_t at, tt_dt_wide *total) {
    int64_t days;
    if (at >= n) return TT_DT_SHORT;
    const char *why = tt_dt_sp_count(s, n, &at, &days);
    if (why) return why;
    tt_dt_letter(s, n, &at, ' ');
    if (!tt_dt_letter(s, n, &at, 'd')) return TT_DT_NOT_DAYS;
    if (tt_dt_letter(s, n, &at, 'a')) {
        if (!tt_dt_letter(s, n, &at, 'y')) return TT_DT_NOT_DAYS;
        tt_dt_letter(s, n, &at, 's');
    }
    tt_dt_letter(s, n, &at, ',');
    tt_dt_letter(s, n, &at, ' ');
    *total = (tt_dt_wide)days * TT_DT_US_DAY;
    return at < n ? tt_dt_sp_hours(s, n, at, true, total) : NULL;
}

static const char *tt_dt_sp_delta(const char *s, int64_t n, tt_N_timedelta *out) {
    int64_t at = n > 0 && (s[0] == '-' || s[0] == '+');
    tt_dt_wide total = 0;
    bool named = n - at < 5 || memchr(s, 'd', (size_t)n) || memchr(s, 'D', (size_t)n);
    const char *why;
    if (at < n && s[at] == 'P') why = tt_dt_sp_period(s, n, at + 1, &total);
    else why = named ? tt_dt_sp_days(s, n, at, &total) : tt_dt_sp_hours(s, n, at, false, &total);
    if (why) return why;
    if (total >= (tt_dt_wide)1000000000 * TT_DT_US_DAY) return "durations may not exceed 999,999,999 days";
    *out = tt_dt_td_wide(s[0] == '-' ? -total : total, 0);
    return NULL;
}

static bool tt_dt_json_type(tt_errors *e, const char *type, const tt_loc *loc, tt_json *input, const char *msg) {
    tt_errors_addf(e, type, loc, input, NULL, "%s", msg);
    return false;
}

static double tt_dt_json_number(const tt_json *node) {
    if (node->kind != TT_JSON_INT) return node->f;
    return node->big ? tt_json_strtod(node->ptr, node->len) : (double)node->i;
}

static bool tt_dt_json_numeric(const tt_json *node, tt_errors *e) {
    bool number = node->kind == TT_JSON_INT ? !node->big || !e || !e->json_mode : node->kind == TT_JSON_FLOAT;
    if (number && e) tt_v_floor(e, TT_LAX);
    return number && (node->kind == TT_JSON_INT || isfinite(node->f));
}

static const char *tt_dt_json_stamp(const tt_json *node, tt_dt_parts *r) {
    return tt_dt_sp_stamp(tt_dt_json_number(node), r);
}

static bool tt_dt_json_text(tt_json *node, tt_errors *e) {
    if (node->kind != TT_JSON_STR) return false;
    tt_v_floor(e, e->json_mode ? TT_STRICT : TT_LAX);
    return true;
}

static const char *tt_dt_sp_day(const char *s, int64_t n, tt_dt_parts *r) {
    double x;
    const char *why = tt_dt_sp_date(s, n, r);
    return why && tt_dt_sp_number(s, n, &x) ? tt_dt_sp_stamp(x, r) : why;
}

typedef const char *(*tt_dt_reader)(const char *s, int64_t n, tt_dt_parts *r);

static const char *tt_dt_sp_either(tt_json *node, tt_errors *e, tt_dt_reader first, tt_dt_reader second, tt_dt_parts *r) {
    const char *why = first(node->ptr, node->len, r);
    if (!why) return NULL;
    tt_v_floor(e, TT_LAX);
    return second(node->ptr, node->len, r);
}

static bool tt_dt_year_zero(tt_errors *e, const char *type, const tt_loc *loc, tt_json *node, const char *head) {
    return tt_fail_why(e, type, loc, node, head, "year 0 is out of range");
}

static bool tt_dt_read_date(tt_json *node, tt_N_date *out, tt_errors *e, const tt_loc *loc) {
    const char *head = "Input should be a valid date or datetime, ", *why;
    const char *inexact = "Datetimes provided to dates should have zero time - e.g. be exact dates";
    tt_dt_parts r = {0};
    if (!tt_dt_json_text(node, e)) {
        if (!tt_dt_json_numeric(node, e)) return tt_dt_json_type(e, "date_type", loc, node, "Input should be a valid date");
        why = tt_dt_json_stamp(node, &r);
    } else {
        why = tt_dt_sp_either(node, e, tt_dt_sp_day, tt_dt_sp_datetime, &r);
    }
    if (why) return tt_fail_why(e, "date_from_datetime_parsing", loc, node, head, why);
    if (!tt_dt_sp_midnight(&r)) return tt_dt_json_type(e, "date_from_datetime_inexact", loc, node, inexact);
    head = "Input should be a valid date in the format YYYY-MM-DD, ";
    if (r.year == 0) return tt_dt_year_zero(e, "date_parsing", loc, node, head);
    *out = tt_dt_date_of(&r);
    return true;
}

static bool tt_dt_read_datetime(tt_json *node, tt_N_datetime *out, tt_errors *e, const tt_loc *loc) {
    const char *head = "Input should be a valid datetime, ", *why;
    tt_dt_parts r = {0};
    if (tt_dt_json_text(node, e)) {
        why = tt_dt_sp_either(node, e, tt_dt_sp_datetime, tt_dt_sp_day, &r);
        if (why) return tt_fail_why(e, "datetime_from_date_parsing", loc, node, "Input should be a valid datetime or date, ", why);
    } else if (tt_dt_json_numeric(node, e)) {
        why = tt_dt_json_stamp(node, &r);
        if (why) return tt_fail_why(e, "datetime_parsing", loc, node, head, why);
    } else {
        return tt_dt_json_type(e, "datetime_type", loc, node, "Input should be a valid datetime");
    }
    if (r.year == 0) return tt_dt_year_zero(e, "datetime_parsing", loc, node, head);
    *out = (tt_N_datetime){r.year, r.month, r.day, r.hour, r.minute, r.second, r.us, 0, r.aware, r.off, 0};
    return true;
}

static bool tt_dt_read_time(tt_json *node, tt_N_time *out, tt_errors *e, const tt_loc *loc) {
    tt_dt_parts r = {0};
    const char *why;
    if (tt_dt_json_text(node, e)) {
        why = tt_dt_sp_time(node->ptr, node->len, &r);
    } else if (tt_dt_json_numeric(node, NULL)) {
        double x = tt_dt_json_number(node);
        tt_v_floor(e, TT_LAX);
        why = x < 0 ? "time in seconds should be positive" : "numeric times may not exceed 86,399 seconds";
        if (x >= 0 && x < 86400) why = tt_dt_sp_stamp(x, &r);
    } else {
        return tt_dt_json_type(e, "time_type", loc, node, "Input should be a valid time");
    }
    if (why) return tt_fail_why(e, "time_parsing", loc, node, "Input should be in a valid time format, ", why);
    *out = (tt_N_time){r.hour, r.minute, r.second, r.us, 0, r.aware, r.off};
    return true;
}

static bool tt_dt_read_timedelta(tt_json *node, tt_N_timedelta *out, tt_errors *e, const tt_loc *loc) {
    const char *why = NULL;
    if (tt_dt_json_text(node, e)) {
        why = tt_dt_sp_delta(node->ptr, node->len, out);
    } else if (!(node->kind == TT_JSON_INT && node->big) && tt_dt_json_numeric(node, e)) {
        double x = tt_dt_json_number(node);
        if (fabs(x) >= 86400000000000.0) why = "durations may not exceed 999,999,999 days";
        else *out = tt_dt_td_wide(node->kind == TT_JSON_INT ? (tt_dt_wide)node->i * 1000000 : (tt_dt_wide)rint(x * 1e6), 0);
    } else {
        return tt_dt_json_type(e, "time_delta_type", loc, node, tt_v_from_text(e) ? "Input should be a valid duration" : "Input should be a valid timedelta");
    }
    const char *head = tt_v_from_text(e) ? "Input should be a valid duration, " : "Input should be a valid timedelta, ";
    return !why || tt_fail_why(e, "time_delta_parsing", loc, node, head, why);
}

typedef struct {
    const char *type, *words, *key, *text;
} tt_dt_limit;

static bool tt_dt_past(tt_json *input, tt_errors *e, const tt_loc *loc, tt_dt_limit c) {
    char ctx[256];
    snprintf(ctx, sizeof ctx, "{\"%s\":\"%s\"}", c.key, c.text);
    tt_errors_addf(e, c.type, loc, input, ctx, "Input should be %s %s", c.words, c.text);
    return false;
}

static bool tt_dt_past_date(const tt_N_date *v, tt_json *input, tt_errors *e, const tt_loc *loc, tt_dt_limit c) {
    (void)v;
    return tt_dt_past(input, e, loc, c);
}

static bool tt_dt_past_timedelta(const tt_N_timedelta *v, tt_json *input, tt_errors *e, const tt_loc *loc, tt_dt_limit c) {
    if (tt_json_typed(input)) return tt_dt_past(input, e, loc, c);
    tt_json seconds = {.kind = TT_JSON_FLOAT, .f = (double)tt_dt_td_us(*v) / 1e6};
    if (!e->json_mode) return tt_dt_past(&seconds, e, loc, c);
    char repr[96], text[96], iso[96];
    tt_json parts[TT_KEPT_PARTS], raw = {.kind = TT_JSON_KEPT, .items = parts, .len = TT_KEPT_PARTS};
    tt_json shown = tt_json_text_node(repr, tt_dt_repr_timedelta(repr, sizeof repr, *v));
    tt_json told = tt_json_text_node(text, tt_dt_text_timedelta(text, sizeof text, *v));
    tt_json json = tt_json_text_node(iso, tt_dt_json_duration(iso, sizeof iso, *v));
    tt_json_kept_parts(parts, shown, told, json, tt_json_text_node("timedelta", 9));
    return tt_dt_past(&raw, e, loc, c);
}
