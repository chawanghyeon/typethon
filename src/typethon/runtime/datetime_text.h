static const char *const tt_dt_days[7] = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"};
static const char *const tt_dt_months[12] = {"January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"};

static int tt_dt_date_text(char *b, size_t n, int64_t y, int64_t m, int64_t d) {
    return snprintf(b, n, "%04lld-%02lld-%02lld", (long long)y, (long long)m, (long long)d);
}

static int tt_dt_off_text(char *b, size_t n, int64_t off, const char *colon) {
    int64_t a = off < 0 ? -off : off;
    int k = snprintf(b, n, "%c%02lld%s%02lld", off < 0 ? '-' : '+', (long long)(a / TT_DT_US_HOUR), colon, (long long)(a / TT_DT_US_MINUTE % 60));
    if (a / TT_DT_US_SEC % 60 || a % TT_DT_US_SEC) k += snprintf(b + k, n - (size_t)k, "%s%02lld", colon, (long long)(a / TT_DT_US_SEC % 60));
    if (a % TT_DT_US_SEC) k += snprintf(b + k, n - (size_t)k, ".%06lld", (long long)(a % TT_DT_US_SEC));
    return k;
}

static int tt_dt_clock_text(char *b, size_t n, int64_t h, int64_t mi, int64_t s, int64_t us, int level) {
    int k = snprintf(b, n, "%02lld", (long long)h);
    if (level >= 1) k += snprintf(b + k, n - (size_t)k, ":%02lld", (long long)mi);
    if (level >= 2) k += snprintf(b + k, n - (size_t)k, ":%02lld", (long long)s);
    if (level == 3) k += snprintf(b + k, n - (size_t)k, ".%03lld", (long long)(us / 1000));
    if (level == 4) k += snprintf(b + k, n - (size_t)k, ".%06lld", (long long)us);
    return k;
}

static int tt_dt_level(tt_str *spec, int64_t us, int line) {
    static const char *const names[5] = {"hours", "minutes", "seconds", "milliseconds", "microseconds"};
    if (spec->len == 4 && memcmp(spec->ptr, "auto", 4) == 0) return us ? 4 : 2;
    for (int i = 0; i < 5; i++)
        if (spec->len == (int64_t)strlen(names[i]) && memcmp(spec->ptr, names[i], (size_t)spec->len) == 0) return i;
    tt_raise(TT_VALUE_ERROR, "Unknown timespec value", line);
    return 2;
}

static int tt_dt_tz_text(char *b, size_t n, int aware, int64_t off, const char *colon) {
    return aware ? tt_dt_off_text(b, n, off, colon) : snprintf(b, n, "%s", "");
}

static int tt_dt_text_date(char *b, size_t n, tt_N_date d) { return tt_dt_date_text(b, n, d.f0, d.f1, d.f2); }

static int tt_dt_text_time(char *b, size_t n, tt_N_time t) {
    int k = tt_dt_clock_text(b, n, t.f0, t.f1, t.f2, t.f3, t.f3 ? 4 : 2);
    return k + tt_dt_tz_text(b + k, n - (size_t)k, (int)t.f5, t.f6, ":");
}

static int tt_dt_text_datetime(char *b, size_t n, tt_N_datetime a) {
    int k = tt_dt_date_text(b, n, a.f0, a.f1, a.f2);
    k += snprintf(b + k, n - (size_t)k, " ");
    k += tt_dt_clock_text(b + k, n - (size_t)k, a.f3, a.f4, a.f5, a.f6, a.f6 ? 4 : 2);
    return k + tt_dt_tz_text(b + k, n - (size_t)k, (int)a.f8, a.f9, ":");
}

static int tt_dt_text_timedelta(char *b, size_t n, tt_N_timedelta t) {
    int k = 0;
    if (t.f0) k = snprintf(b, n, "%lld day%s, ", (long long)t.f0, t.f0 == 1 || t.f0 == -1 ? "" : "s");
    k += snprintf(b + k, n - (size_t)k, "%lld:%02lld:%02lld", (long long)(t.f1 / 3600), (long long)(t.f1 / 60 % 60), (long long)(t.f1 % 60));
    if (t.f2) k += snprintf(b + k, n - (size_t)k, ".%06lld", (long long)t.f2);
    return k;
}

static int tt_dt_text_timezone(char *b, size_t n, tt_N_timezone z) {
    if (z.f0 == 0) return snprintf(b, n, "UTC");
    int k = snprintf(b, n, "UTC");
    return k + tt_dt_off_text(b + k, n - (size_t)k, z.f0, ":");
}

static int tt_dt_paren(char *b, size_t n, int k) { return k + snprintf(b + k, n - (size_t)k, ")"); }

static int tt_dt_tz_repr(char *b, size_t n, int64_t off) {
    if (off == 0) return snprintf(b, n, "datetime.timezone.utc");
    int k = snprintf(b, n, "datetime.timezone(");
    k += tt_dt_td_repr_text(b + k, n - (size_t)k, tt_dt_td_wide(off, 0));
    return tt_dt_paren(b, n, k);
}

static int tt_dt_repr_tail(char *b, size_t n, int aware, int64_t off, int64_t fold, int64_t zone) {
    int k = fold ? snprintf(b, n, ", fold=1") : 0;
    if (aware) {
        k += snprintf(b + k, n - (size_t)k, ", tzinfo=");
        k += zone ? tt_zi_repr(b + k, n - (size_t)k, zone) : tt_dt_tz_repr(b + k, n - (size_t)k, off);
    }
    return tt_dt_paren(b, n, k);
}

static int tt_dt_repr_date(char *b, size_t n, tt_N_date d) {
    return snprintf(b, n, "datetime.date(%lld, %lld, %lld)", (long long)d.f0, (long long)d.f1, (long long)d.f2);
}

static int tt_dt_repr_time(char *b, size_t n, tt_N_time t) {
    int k = snprintf(b, n, "datetime.time(%lld, %lld", (long long)t.f0, (long long)t.f1);
    if (t.f2 || t.f3) k += snprintf(b + k, n - (size_t)k, ", %lld", (long long)t.f2);
    if (t.f3) k += snprintf(b + k, n - (size_t)k, ", %lld", (long long)t.f3);
    return k + tt_dt_repr_tail(b + k, n - (size_t)k, (int)t.f5, t.f6, t.f4, 0);
}

static int tt_dt_repr_datetime(char *b, size_t n, tt_N_datetime a) {
    int k = snprintf(b, n, "datetime.datetime(%lld, %lld, %lld, %lld, %lld", (long long)a.f0, (long long)a.f1, (long long)a.f2, (long long)a.f3, (long long)a.f4);
    if (a.f5 || a.f6) k += snprintf(b + k, n - (size_t)k, ", %lld", (long long)a.f5);
    if (a.f6) k += snprintf(b + k, n - (size_t)k, ", %lld", (long long)a.f6);
    return k + tt_dt_repr_tail(b + k, n - (size_t)k, (int)a.f8, a.f9, a.f7, a.f10);
}

static int tt_dt_repr_timedelta(char *b, size_t n, tt_N_timedelta t) { return tt_dt_td_repr_text(b, n, t); }
static int tt_dt_repr_timezone(char *b, size_t n, tt_N_timezone z) { return tt_dt_tz_repr(b, n, z.f0); }

static int tt_dt_repr_IsoCalendarDate(char *b, size_t n, tt_N_IsoCalendarDate c) {
    return snprintf(b, n, "datetime.IsoCalendarDate(year=%lld, week=%lld, weekday=%lld)", (long long)c.f0, (long long)c.f1, (long long)c.f2);
}

#define TT_DT_SHOWN(T, STR) \
    static void tt_print_N_##T(tt_N_##T *p) { char b[320]; tt_out_put(b, (size_t)STR(b, sizeof b, *p)); } \
    static void tt_repr_N_##T(tt_N_##T *p) { char b[320]; tt_out_put(b, (size_t)tt_dt_repr_##T(b, sizeof b, *p)); }

static int tt_dt_text_IsoCalendarDate(char *b, size_t n, tt_N_IsoCalendarDate c) { return tt_dt_repr_IsoCalendarDate(b, n, c); }

TT_DT_SHOWN(date, tt_dt_text_date)
TT_DT_SHOWN(time, tt_dt_text_time)
TT_DT_SHOWN(datetime, tt_dt_text_datetime)
TT_DT_SHOWN(timedelta, tt_dt_text_timedelta)
TT_DT_SHOWN(timezone, tt_dt_text_timezone)
TT_DT_SHOWN(IsoCalendarDate, tt_dt_text_IsoCalendarDate)

static void tt_print_N_ZoneInfo(tt_N_ZoneInfo *p) {
    tt_str key = tt_zi_key_view(p->f0);
    tt_out_put(key.ptr, (size_t)key.len);
}

static void tt_repr_N_ZoneInfo(tt_N_ZoneInfo *p) {
    tt_text shown = {0};
    tt_zi_repr_text(&shown, p->f0);
    tt_out_put(shown.ptr, shown.len);
    tt_free(shown.ptr);
}

static tt_str tt_dt_date_isoformat(tt_N_date d, int line) {
    char b[32];
    return tt_str_new(b, tt_dt_text_date(b, sizeof b, d));
}

static tt_str tt_dt_time_isoformat(tt_N_time t, tt_str *spec, int line) {
    char b[64];
    int level = tt_dt_level(spec, t.f3, line);
    int k = tt_dt_clock_text(b, sizeof b, t.f0, t.f1, t.f2, t.f3, level);
    k += tt_dt_tz_text(b + k, sizeof b - (size_t)k, (int)t.f5, t.f6, ":");
    return tt_str_new(b, k);
}

static tt_str tt_dt_datetime_isoformat(tt_N_datetime a, tt_str *sep, tt_str *spec, int line) {
    char b[96];
    if (sep->chars != 1) {
        tt_raise(TT_TYPE_ERROR, "isoformat() argument 1 must be a unicode character, not str", line);
        return tt_no_str();
    }
    int level = tt_dt_level(spec, a.f6, line);
    int k = tt_dt_date_text(b, sizeof b, a.f0, a.f1, a.f2);
    memcpy(b + k, sep->ptr, (size_t)sep->len);
    k += (int)sep->len;
    k += tt_dt_clock_text(b + k, sizeof b - (size_t)k, a.f3, a.f4, a.f5, a.f6, level);
    k += tt_dt_tz_text(b + k, sizeof b - (size_t)k, (int)a.f8, a.f9, ":");
    return tt_str_new(b, k);
}

typedef struct {
    int64_t year, month, day, hour, minute, second, us, aware, off, fold, zone;
} tt_dt_parts;

static void tt_dt_put_text(tt_str *r, tt_text *text) { *r = tt_text_str(text); }

static void tt_dt_pad(int64_t v, int width, char fill) {
    char b[24];
    int k = snprintf(b, sizeof b, "%lld", (long long)v);
    for (int i = k; i < width; i++) tt_out_char(fill);
    tt_out_put(b, (size_t)k);
}

static void tt_dt_clock12(const tt_dt_parts *p) { tt_dt_pad(p->hour % 12 == 0 ? 12 : p->hour % 12, 2, '0'); }

static int64_t tt_dt_yday(const tt_dt_parts *p) { return tt_dt_ymd2ord(p->year, p->month, p->day) - tt_dt_before_year(p->year) - 1; }

static int tt_dt_zone_name(char *b, size_t n, const tt_dt_parts *p) {
    int64_t secs = (tt_dt_ymd2ord(p->year, p->month, p->day) - TT_DT_EPOCH_ORD) * 86400 + p->hour * 3600 + p->minute * 60 + p->second;
    if (!p->aware) return 0;
    if (!p->zone) return tt_dt_text_timezone(b, n, (tt_N_timezone){p->off});
    return snprintf(b, n, "%s", tt_zi_lookup(p->zone, secs, p->year, p->fold)->abbr);
}

static bool tt_dt_directive(const tt_dt_parts *p, char c) {
    int64_t ord = tt_dt_ymd2ord(p->year, p->month, p->day), wd = (ord + 6) % 7, yday = tt_dt_yday(p);
    char b[64];
    int k;
    switch (c) {
    case 'a': tt_out_put(tt_dt_days[wd], 3); break;
    case 'A': tt_out_text(tt_dt_days[wd]); break;
    case 'w': tt_dt_pad((wd + 1) % 7, 1, '0'); break;
    case 'u': tt_dt_pad(wd + 1, 1, '0'); break;
    case 'd': tt_dt_pad(p->day, 2, '0'); break;
    case 'e': tt_dt_pad(p->day, 2, ' '); break;
    case 'b': case 'h': tt_out_put(tt_dt_months[p->month - 1], 3); break;
    case 'B': tt_out_text(tt_dt_months[p->month - 1]); break;
    case 'm': tt_dt_pad(p->month, 2, '0'); break;
    case 'y': tt_dt_pad(p->year % 100, 2, '0'); break;
    case 'Y': tt_dt_pad(p->year, 4, '0'); break;
    case 'H': tt_dt_pad(p->hour, 2, '0'); break;
    case 'I': tt_dt_clock12(p); break;
    case 'p': tt_out_text(p->hour < 12 ? "AM" : "PM"); break;
    case 'M': tt_dt_pad(p->minute, 2, '0'); break;
    case 'S': tt_dt_pad(p->second, 2, '0'); break;
    case 'f': tt_dt_pad(p->us, 6, '0'); break;
    case 'j': tt_dt_pad(yday + 1, 3, '0'); break;
    case 'U': tt_dt_pad((yday + 7 - (wd + 1) % 7) / 7, 2, '0'); break;
    case 'W': tt_dt_pad((yday + 7 - wd) / 7, 2, '0'); break;
    case 'G': tt_dt_pad(tt_dt_iso_of(p->year, p->month, p->day).f0, 4, '0'); break;
    case 'V': tt_dt_pad(tt_dt_iso_of(p->year, p->month, p->day).f1, 2, '0'); break;
    case 'z': k = tt_dt_tz_text(b, sizeof b, (int)p->aware, p->off, ""); tt_out_put(b, (size_t)k); break;
    case 'Z': k = tt_dt_zone_name(b, sizeof b, p); tt_out_put(b, (size_t)k); break;
    case 'c': tt_out_format("%.3s %.3s %2lld %02lld:%02lld:%02lld %04lld", tt_dt_days[wd], tt_dt_months[p->month - 1], (long long)p->day, (long long)p->hour, (long long)p->minute, (long long)p->second, (long long)p->year); break;
    case 'x': case 'D': tt_out_format("%02lld/%02lld/%02lld", (long long)p->month, (long long)p->day, (long long)(p->year % 100)); break;
    case 'X': case 'T': tt_out_format("%02lld:%02lld:%02lld", (long long)p->hour, (long long)p->minute, (long long)p->second); break;
    case 'R': tt_out_format("%02lld:%02lld", (long long)p->hour, (long long)p->minute); break;
    case 'F': tt_out_format("%04lld-%02lld-%02lld", (long long)p->year, (long long)p->month, (long long)p->day); break;
    case 'n': tt_out_char('\n'); break;
    case 't': tt_out_char('\t'); break;
    case '%': tt_out_char('%'); break;
    default: return false;
    }
    return true;
}

static tt_str tt_dt_strftime_parts(tt_dt_parts parts, tt_str *fmt, int line) {
    const tt_dt_parts *p = &parts;
    tt_text text = {0};
    tt_text *was = tt_capture(&text);
    bool ok = true;
    for (int64_t i = 0; i < fmt->len && ok; i++) {
        if (fmt->ptr[i] != '%' || i + 1 == fmt->len) tt_out_char((unsigned char)fmt->ptr[i]);
        else ok = tt_dt_directive(p, fmt->ptr[++i]);
    }
    tt_capture(was);
    if (!ok) {
        tt_raise(TT_VALUE_ERROR, "Invalid format string", line);
        tt_free(text.ptr);
        return tt_no_str();
    }
    return tt_text_str(&text);
}

static tt_str tt_dt_date_strftime(tt_N_date d, tt_str *fmt, int line) {
    return tt_dt_strftime_parts((tt_dt_parts){d.f0, d.f1, d.f2, 0, 0, 0, 0, 0, 0, 0, 0}, fmt, line);
}

static tt_str tt_dt_time_strftime(tt_N_time t, tt_str *fmt, int line) {
    return tt_dt_strftime_parts((tt_dt_parts){1900, 1, 1, t.f0, t.f1, t.f2, t.f3, t.f5, t.f6, t.f4, 0}, fmt, line);
}

static tt_str tt_dt_datetime_strftime(tt_N_datetime a, tt_str *fmt, int line) {
    return tt_dt_strftime_parts((tt_dt_parts){a.f0, a.f1, a.f2, a.f3, a.f4, a.f5, a.f6, a.f8, a.f9, a.f7, a.f10}, fmt, line);
}

static bool tt_dt_digits(const char *p, int n, int64_t *out) {
    int64_t v = 0;
    for (int i = 0; i < n; i++) {
        if (p[i] < '0' || p[i] > '9') return false;
        v = v * 10 + (p[i] - '0');
    }
    *out = v;
    return true;
}

static bool tt_dt_iso_to_ord(int64_t year, int64_t week, int64_t day, int64_t *ord) {
    if (year < 1 || year > 9999 || week < 1 || week > 53 || day < 1 || day > 7) return false;
    if (week == 53 && tt_dt_iso_of(year, 12, 28).f1 != 53) return false;
    *ord = tt_dt_week1_monday(year) + (week - 1) * 7 + (day - 1);
    return *ord >= 1 && *ord <= TT_DT_MAXORD;
}

static bool tt_dt_parse_date(const char *s, int n, int64_t *y, int64_t *m, int64_t *d) {
    if ((n != 7 && n != 8 && n != 10) || !tt_dt_digits(s, 4, y)) return false;
    bool sep = s[4] == '-';
    int pos = 4 + sep;
    if (s[pos] == 'W') {
        int64_t week, day = 1, ord;
        if (!tt_dt_digits(s + pos + 1, 2, &week)) return false;
        pos += 3;
        if (n > pos) {
            if ((s[pos] == '-') != sep || !tt_dt_digits(s + pos + sep, 1, &day)) return false;
            pos += sep + 1;
        }
        if (pos != n || !tt_dt_iso_to_ord(*y, week, day, &ord)) return false;
        tt_dt_ord2ymd(ord, y, m, d);
        return true;
    }
    if (!tt_dt_digits(s + pos, 2, m) || (s[pos + 2] == '-') != sep) return false;
    pos += 2 + sep;
    return tt_dt_digits(s + pos, 2, d) && pos + 2 == n;
}

static int tt_dt_hms(const char *p, const char *end, int64_t *v) {
    bool sep = true;
    v[0] = v[1] = v[2] = v[3] = 0;
    for (int i = 0; i < 3; i++) {
        if (!tt_dt_digits(p, 2, &v[i])) return -3;
        char c = p[2];
        p += 3;
        if (i == 0) sep = c == ':';
        if (p >= end) return c != '\0';
        if (sep && c == ':') continue;
        if (c == '.' || c == ',') break;
        if (!sep) p--;
        else return -4;
    }
    int64_t left = end - p, take = left >= 6 ? 6 : left;
    if (take == 0 || !tt_dt_digits(p, (int)take, &v[3])) return -3;
    for (int64_t i = take; i < 6; i++) v[3] *= 10;
    p += take;
    while (*p >= '0' && *p <= '9') p++;
    return *p != '\0';
}

static bool tt_dt_parse_time(const char *s, int n, int64_t *v, int64_t *aware, int64_t *off) {
    int zone = n;
    for (int i = 0; i < n; i++)
        if (s[i] == '+' || s[i] == '-' || s[i] == 'Z') {
            zone = i;
            break;
        }
    int rv = tt_dt_hms(s, s + zone, v);
    *aware = *off = 0;
    if (rv < 0) return false;
    if (zone == n) return rv == 0;
    *aware = 1;
    if (s[zone] == 'Z') return zone + 1 == n;
    int64_t t[4];
    if (n - zone - 1 == 2) {
        if (!tt_dt_digits(s + zone + 1, 2, t)) return false;
        t[1] = t[2] = t[3] = 0;
    } else if (tt_dt_hms(s + zone + 1, s + n, t) < 0) return false;
    *off = (t[0] * 3600 + t[1] * 60 + t[2]) * TT_DT_US_SEC + t[3];
    if (s[zone] == '-') *off = -*off;
    return true;
}

static int tt_dt_split(const char *s, int n) {
    if (n == 7) return 7;
    if (s[4] == '-') {
        if (s[5] != 'W') return 10;
        if (n > 8 && s[8] == '-') return n > 10 && s[10] >= '0' && s[10] <= '9' ? 8 : 10;
        return 8;
    }
    if (s[4] != 'W') return 8;
    int i = 7;
    while (i < n && s[i] >= '0' && s[i] <= '9') i++;
    return i < 9 ? i : i % 2 == 0 ? 7 : 8;
}

static bool tt_dt_iso_text(tt_str *s, char *b, size_t size) {
    if (s->len >= (int64_t)size) return false;
    memcpy(b, s->ptr, (size_t)s->len);
    b[s->len] = '\0';
    return true;
}

static void tt_dt_invalid(tt_str *s, int line) {
    char msg[320];
    snprintf(msg, sizeof msg, "Invalid isoformat string: '%.*s'", (int)(s->len > 200 ? 200 : s->len), s->ptr);
    tt_raise(TT_VALUE_ERROR, msg, line);
}

static tt_N_date tt_dt_date_fromisoformat(tt_str *s, int line) {
    char b[64];
    int64_t y = 0, m = 0, d = 0;
    if (!tt_dt_iso_text(s, b, sizeof b) || !tt_dt_parse_date(b, (int)s->len, &y, &m, &d)) {
        tt_dt_invalid(s, line);
        return (tt_N_date){1, 1, 1};
    }
    return tt_dt_date(y, m, d, line);
}

static tt_N_time tt_dt_time_fromisoformat(tt_str *s, int line) {
    char b[64];
    int64_t v[4], aware, off;
    const char *p = b + (s->len > 0 && s->ptr[0] == 'T');
    if (!tt_dt_iso_text(s, b, sizeof b) || !tt_dt_parse_time(p, (int)(s->len - (p - b)), v, &aware, &off)) {
        tt_dt_invalid(s, line);
        return (tt_N_time){0, 0, 0, 0, 0, 0, 0};
    }
    if (aware && !tt_dt_off_ok(off, line)) return (tt_N_time){0, 0, 0, 0, 0, 0, 0};
    return tt_dt_time(v[0], v[1], v[2], v[3], aware, off, 0, line);
}

static tt_N_datetime tt_dt_datetime_fromisoformat(tt_str *s, int line) {
    char b[128];
    int64_t y = 0, m = 0, d = 0, v[4] = {0, 0, 0, 0}, aware = 0, off = 0;
    int n = (int)s->len, cut;
    bool ok = tt_dt_iso_text(s, b, sizeof b) && n >= 7;
    cut = ok ? tt_dt_split(b, n) : 0;
    ok = ok && cut <= n && tt_dt_parse_date(b, cut, &y, &m, &d);
    if (ok && n > cut + 1) ok = tt_dt_parse_time(b + cut + 1, n - cut - 1, v, &aware, &off);
    else if (ok && n == cut + 1) ok = false;
    if (!ok) {
        tt_dt_invalid(s, line);
        return tt_dt_nodatetime();
    }
    if (aware && !tt_dt_off_ok(off, line)) return tt_dt_nodatetime();
    return tt_dt_datetime(y, m, d, v[0], v[1], v[2], v[3], aware, off, 0, line);
}

static bool tt_dt_number(const char **p, const char *end, int lo, int hi, int64_t *out) {
    int64_t v;
    if (*p < end && tt_dt_digits(*p, 1, &v)) {
        int64_t w;
        if (*p + 1 < end && tt_dt_digits(*p + 1, 1, &w) && v * 10 + w >= lo && v * 10 + w <= hi) v = v * 10 + w, *p += 2;
        else *p += 1;
        *out = v;
        return v >= lo && v <= hi;
    }
    return false;
}

static bool tt_dt_name(const char **p, const char *end, const char *const *names, int count, int abbreviated, int64_t *out) {
    for (int i = 0; i < count; i++) {
        size_t len = abbreviated ? 3 : strlen(names[i]);
        if ((size_t)(end - *p) >= len && strncasecmp(*p, names[i], len) == 0) {
            *p += len;
            *out = i;
            return true;
        }
    }
    return false;
}

static bool tt_dt_scan(const char **p, const char *end, char c, tt_dt_parts *r, int64_t *pm, int64_t *yday, int64_t *century) {
    int64_t v = 0;
    bool ok = true;
    switch (c) {
    case 'Y': ok = *p + 4 <= end && tt_dt_digits(*p, 4, &r->year); *p += 4; break;
    case 'y': ok = *p + 2 <= end && tt_dt_digits(*p, 2, &v); *p += 2; r->year = v + (v < 69 ? 2000 : 1900); break;
    case 'm': ok = tt_dt_number(p, end, 1, 12, &r->month); break;
    case 'd': if (*p < end && **p == ' ') (*p)++; ok = tt_dt_number(p, end, 1, 31, &r->day); break;
    case 'H': ok = tt_dt_number(p, end, 0, 23, &r->hour); break;
    case 'I': ok = tt_dt_number(p, end, 1, 12, &r->hour); *century = 1; break;
    case 'M': ok = tt_dt_number(p, end, 0, 59, &r->minute); break;
    case 'S': ok = tt_dt_number(p, end, 0, 61, &r->second); if (r->second > 59) r->second = 59; break;
    case 'j': ok = tt_dt_number(p, end, 1, 366, yday); break;
    case 'p': ok = end - *p >= 2 && (strncasecmp(*p, "AM", 2) == 0 || strncasecmp(*p, "PM", 2) == 0); *pm = ok && ((*p)[0] | 32) == 'p'; *p += 2; break;
    case 'b': case 'B': ok = tt_dt_name(p, end, tt_dt_months, 12, c == 'b', &v); r->month = v + 1; break;
    case 'a': case 'A': ok = tt_dt_name(p, end, tt_dt_days, 7, c == 'a', &v); break;
    case 'f': {
        int k = 0;
        for (v = 0; k < 6 && *p < end && **p >= '0' && **p <= '9'; k++, (*p)++) v = v * 10 + (**p - '0');
        ok = k > 0;
        for (int i = k; i < 6; i++) v *= 10;
        r->us = v;
        break;
    }
    case 'z': {
        ok = *p < end;
        if (ok && **p == 'Z') { (*p)++; r->aware = 1; r->off = 0; break; }
        int64_t t[3] = {0, 0, 0};
        bool neg = ok && **p == '-';
        ok = ok && (**p == '+' || **p == '-') && *p + 3 <= end && tt_dt_digits(*p + 1, 2, &t[0]);
        *p += 3;
        if (ok && *p < end && **p == ':') (*p)++;
        if (ok && *p + 2 <= end && tt_dt_digits(*p, 2, &t[1]) && t[1] < 60) *p += 2;
        else ok = false;
        r->aware = 1;
        r->off = (t[0] * 3600 + t[1] * 60) * TT_DT_US_SEC * (neg ? -1 : 1);
        break;
    }
    case '%': ok = *p < end && **p == '%'; (*p)++; break;
    default: ok = false;
    }
    return ok;
}

static void tt_dt_mismatch(tt_str *s, tt_str *fmt, const char *rest, int line) {
    char msg[512];
    int64_t more = rest ? s->ptr + s->len - rest : 0;
    int cut = (int)(s->len > 200 ? 200 : s->len), cap = (int)(fmt->len > 200 ? 200 : fmt->len);
    if (rest) snprintf(msg, sizeof msg, "unconverted data remains: %.*s", (int)(more > 200 ? 200 : more), rest);
    else snprintf(msg, sizeof msg, "time data '%.*s' does not match format '%.*s'", cut, s->ptr, cap, fmt->ptr);
    tt_raise(TT_VALUE_ERROR, msg, line);
}

static tt_N_datetime tt_dt_datetime_strptime(tt_str *s, tt_str *fmt, int line) {
    tt_dt_parts r = {1900, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0};
    const char *p = s->ptr, *end = s->ptr + s->len;
    int64_t pm = 0, yday = 0, twelve = 0;
    bool ok = true;
    for (int64_t i = 0; ok && i < fmt->len; i++) {
        char c = fmt->ptr[i];
        if (c == '%' && i + 1 < fmt->len) ok = tt_dt_scan(&p, end, fmt->ptr[++i], &r, &pm, &yday, &twelve);
        else if (isspace((unsigned char)c)) {
            ok = p < end && isspace((unsigned char)*p);
            while (p < end && isspace((unsigned char)*p)) p++;
        } else ok = p < end && *p++ == c;
    }
    if (!ok || p > end) {
        tt_dt_mismatch(s, fmt, NULL, line);
        return tt_dt_nodatetime();
    }
    if (p < end) {
        tt_dt_mismatch(s, fmt, p, line);
        return tt_dt_nodatetime();
    }
    if (twelve) r.hour = r.hour % 12 + (pm ? 12 : 0);
    if (yday) tt_dt_ord2ymd(tt_dt_before_year(r.year) + yday, &r.year, &r.month, &r.day);
    return tt_dt_datetime(r.year, r.month, r.day, r.hour, r.minute, r.second, r.us, r.aware, r.off, 0, line);
}
