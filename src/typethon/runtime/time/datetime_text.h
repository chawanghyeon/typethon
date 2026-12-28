static const char *const tt_dt_days[7] = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"};
static const char *const tt_dt_months[12] = {"January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"};

static int tt_dt_put(char *b, int k, const char *head, int64_t v, int width) {
    while (*head) b[k++] = *head++;
    k += tt_put_digits(b + k, (uint64_t)v, width);
    b[k] = '\0';
    return k;
}

static int tt_dt_date_text(char *b, int64_t y, int64_t m, int64_t d) {
    int k = tt_dt_put(b, 0, "", y, 4);
    k = tt_dt_put(b, k, "-", m, 2);
    return tt_dt_put(b, k, "-", d, 2);
}

static int tt_dt_off_text(char *b, int64_t off, const char *colon) {
    int64_t a = off < 0 ? -off : off;
    int k = tt_dt_put(b, 0, off < 0 ? "-" : "+", a / TT_DT_US_HOUR, 2);
    k = tt_dt_put(b, k, colon, a / TT_DT_US_MINUTE % 60, 2);
    if (a / TT_DT_US_SEC % 60 || a % TT_DT_US_SEC) k = tt_dt_put(b, k, colon, a / TT_DT_US_SEC % 60, 2);
    return a % TT_DT_US_SEC ? tt_dt_put(b, k, ".", a % TT_DT_US_SEC, 6) : k;
}

static int tt_dt_clock_text(char *b, int64_t h, int64_t mi, int64_t s, int64_t us, int level) {
    int k = tt_dt_put(b, 0, "", h, 2);
    if (level >= 1) k = tt_dt_put(b, k, ":", mi, 2);
    if (level >= 2) k = tt_dt_put(b, k, ":", s, 2);
    if (level == 3) k = tt_dt_put(b, k, ".", us / 1000, 3);
    return level == 4 ? tt_dt_put(b, k, ".", us, 6) : k;
}

static int tt_dt_level(tt_str *spec, int64_t us, int line) {
    static const char *const names[5] = {"hours", "minutes", "seconds", "milliseconds", "microseconds"};
    if (spec->len == 4 && memcmp(spec->ptr, "auto", 4) == 0) return us ? 4 : 2;
    for (int i = 0; i < 5; i++)
        if (spec->len == (int64_t)strlen(names[i]) && memcmp(spec->ptr, names[i], (size_t)spec->len) == 0) return i;
    tt_raise(TT_VALUE_ERROR, "Unknown timespec value", line);
    return 2;
}

static int tt_dt_tz_text(char *b, int aware, int64_t off, const char *colon) {
    b[0] = '\0';
    return aware ? tt_dt_off_text(b, off, colon) : 0;
}

static int tt_dt_text_date(char *b, size_t n, tt_N_date d) { return tt_dt_date_text(b, d.f0, d.f1, d.f2); }

static int tt_dt_text_time(char *b, size_t n, tt_N_time t) {
    int k = tt_dt_clock_text(b, t.f0, t.f1, t.f2, t.f3, t.f3 ? 4 : 2);
    return k + tt_dt_tz_text(b + k, (int)t.f5, t.f6, ":");
}

static int tt_dt_moment_text(char *b, tt_N_datetime a, const char *sep, int64_t n, int level) {
    int k = (int)tt_put(b, tt_dt_date_text(b, a.f0, a.f1, a.f2), sep, n);
    k += tt_dt_clock_text(b + k, a.f3, a.f4, a.f5, a.f6, level);
    return k + tt_dt_tz_text(b + k, (int)a.f8, a.f9, ":");
}

static int tt_dt_text_datetime(char *b, size_t n, tt_N_datetime a) {
    return tt_dt_moment_text(b, a, " ", 1, a.f6 ? 4 : 2);
}

static int tt_dt_text_timedelta(char *b, size_t n, tt_N_timedelta t) {
    int k = 0;
    if (t.f0) k = snprintf(b, n, "%lld day%s, ", (long long)t.f0, t.f0 == 1 || t.f0 == -1 ? "" : "s");
    k = tt_dt_put(b, k, "", t.f1 / 3600, 1);
    k = tt_dt_put(b, k, ":", t.f1 / 60 % 60, 2);
    k = tt_dt_put(b, k, ":", t.f1 % 60, 2);
    return t.f2 ? tt_dt_put(b, k, ".", t.f2, 6) : k;
}

static int tt_dt_text_timezone(char *b, size_t n, tt_N_timezone z) {
    if (z.f0 == 0) return snprintf(b, n, "UTC");
    int k = snprintf(b, n, "UTC");
    return k + tt_dt_off_text(b + k, z.f0, ":");
}

static int tt_dt_paren(char *b, size_t n, int k) { return k + snprintf(b + k, n - (size_t)k, ")"); }

static int tt_dt_tz_repr(char *b, size_t n, int64_t off, const char *name) {
    if (off == 0 && !*name) return snprintf(b, n, "datetime.timezone.utc");
    int k = snprintf(b, n, "datetime.timezone(");
    k += tt_dt_td_repr_text(b + k, n - (size_t)k, tt_dt_td_wide(off, 0));
    if (*name) k += snprintf(b + k, n - (size_t)k, ", '%s'", name);
    return tt_dt_paren(b, n, k);
}

static int tt_dt_zone_repr(char *b, size_t n, int64_t off, int64_t zone) {
    const tt_zone *z = tt_zi_zone(zone);
    if (z && !tt_zi_local(z)) return tt_zi_repr(b, n, zone);
    return tt_dt_tz_repr(b, n, off, z ? z->after.std.abbr : "");
}

static int tt_dt_repr_tail(char *b, size_t n, int aware, int64_t off, int64_t fold, int64_t zone) {
    int k = fold ? snprintf(b, n, ", fold=1") : 0;
    if (aware) {
        k += snprintf(b + k, n - (size_t)k, ", tzinfo=");
        k += tt_dt_zone_repr(b + k, n - (size_t)k, off, zone);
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
static int tt_dt_repr_timezone(char *b, size_t n, tt_N_timezone z) { return tt_dt_tz_repr(b, n, z.f0, ""); }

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

static void tt_print_N_tzinfo(tt_N_tzinfo *p) {
    const tt_zone *z = tt_dt_tz_zone(p);
    if (!z) tt_print_N_timezone(&(tt_N_timezone){p->f1});
    else if (tt_zi_local(z)) tt_out_text(z->after.std.abbr);
    else tt_print_N_ZoneInfo(&(tt_N_ZoneInfo){p->f1});
}

static void tt_repr_N_tzinfo(tt_N_tzinfo *p) {
    const tt_zone *z = tt_dt_tz_zone(p);
    char b[160];
    if (!z) tt_repr_N_timezone(&(tt_N_timezone){p->f1});
    else if (tt_zi_local(z)) tt_out_put(b, (size_t)tt_dt_zone_repr(b, sizeof b, z->after.std.utcoff * TT_DT_US_SEC, p->f1));
    else tt_repr_N_ZoneInfo(&(tt_N_ZoneInfo){p->f1});
}

static tt_str tt_dt_date_isoformat(tt_N_date d, int line) {
    char b[32];
    return tt_str_new(b, tt_dt_text_date(b, sizeof b, d));
}

static tt_str tt_dt_time_isoformat(tt_N_time t, tt_str *spec, int line) {
    char b[64];
    int level = tt_dt_level(spec, t.f3, line);
    int k = tt_dt_clock_text(b, t.f0, t.f1, t.f2, t.f3, level);
    k += tt_dt_tz_text(b + k, (int)t.f5, t.f6, ":");
    return tt_str_new(b, k);
}

static tt_str tt_dt_datetime_isoformat(tt_N_datetime a, tt_str *sep, tt_str *spec, int line) {
    char b[96];
    if (sep->chars != 1) {
        tt_raise(TT_TYPE_ERROR, "isoformat() argument 1 must be a unicode character, not str", line);
        return tt_no_str();
    }
    return tt_str_new(b, tt_dt_moment_text(b, a, sep->ptr, sep->len, tt_dt_level(spec, a.f6, line)));
}

typedef struct {
    int64_t year, month, day, hour, minute, second, us, aware, off, fold, zone;
} tt_dt_parts;

static void tt_dt_pad(int64_t v, int width, char fill) {
    char b[24];
    tt_str shown = tt_int_text(b, v);
    for (int64_t i = shown.len; i < width; i++) tt_out_char(fill);
    tt_out_put(shown.ptr, (size_t)shown.len);
}

static void tt_dt_clock12(const tt_dt_parts *p, char fill) { tt_dt_pad(p->hour % 12 == 0 ? 12 : p->hour % 12, 2, fill); }
static const char *tt_dt_half(const tt_dt_parts *p) { return p->hour < 12 ? "AM" : "PM"; }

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
    case 'C': tt_dt_pad(p->year / 100, 2, '0'); break;
    case 'H': tt_dt_pad(p->hour, 2, '0'); break;
    case 'k': tt_dt_pad(p->hour, 2, ' '); break;
    case 'I': tt_dt_clock12(p, '0'); break;
    case 'l': tt_dt_clock12(p, ' '); break;
    case 'p': tt_out_text(tt_dt_half(p)); break;
    case 'r': tt_dt_clock12(p, '0'); tt_out_format(":%02lld:%02lld %s", (long long)p->minute, (long long)p->second, tt_dt_half(p)); break;
    case 'M': tt_dt_pad(p->minute, 2, '0'); break;
    case 'S': tt_dt_pad(p->second, 2, '0'); break;
    case 'f': tt_dt_pad(p->us, 6, '0'); break;
    case 'j': tt_dt_pad(yday + 1, 3, '0'); break;
    case 'U': tt_dt_pad((yday + 7 - (wd + 1) % 7) / 7, 2, '0'); break;
    case 'W': tt_dt_pad((yday + 7 - wd) / 7, 2, '0'); break;
    case 'G': tt_dt_pad(tt_dt_iso_of(p->year, p->month, p->day).f0, 4, '0'); break;
    case 'g': tt_dt_pad(tt_dt_iso_of(p->year, p->month, p->day).f0 % 100, 2, '0'); break;
    case 'V': tt_dt_pad(tt_dt_iso_of(p->year, p->month, p->day).f1, 2, '0'); break;
#ifdef __APPLE__
    case 'v': tt_out_format("%2lld-%.3s-%04lld", (long long)p->day, tt_dt_months[p->month - 1], (long long)p->year); break;
#endif
    case 'z': k = tt_dt_tz_text(b, (int)p->aware, p->off, ""); tt_out_put(b, (size_t)k); break;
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

static bool tt_dt_unpadded(const tt_dt_parts *p, char c) {
    struct tm at = {.tm_sec = (int)p->second, .tm_min = (int)p->minute, .tm_hour = (int)p->hour, .tm_mday = (int)p->day};
    char how[] = {'%', '-', c, 0}, b[16];
    if (!c || !strchr("dmyHIMSj", c)) return false;
    at.tm_mon = (int)p->month - 1;
    at.tm_year = (int)p->year - 1900;
    at.tm_yday = (int)tt_dt_yday(p);
    size_t n = strftime(b, sizeof b, how, &at);
    tt_out_put(b, n);
    return true;
}

static tt_str tt_dt_strftime_parts(tt_dt_parts parts, tt_str *fmt, int line) {
    const tt_dt_parts *p = &parts;
    tt_text text = {0};
    tt_text *was = tt_capture(&text);
    bool ok = true;
    const char *cut = TT_PYTHON < 312 && fmt->len > 0 ? memchr(fmt->ptr, 0, (size_t)fmt->len) : NULL;
    int64_t len = cut != NULL ? cut - fmt->ptr : fmt->len;
    for (int64_t i = 0; i < len && ok; i++) {
        if (fmt->ptr[i] != '%' || i + 1 == len) {
            tt_out_char((unsigned char)fmt->ptr[i]);
        } else if (fmt->ptr[i + 1] == '-' && i + 2 < len) {
            i += 2;
            ok = tt_dt_unpadded(p, fmt->ptr[i]);
        } else {
            ok = tt_dt_directive(p, fmt->ptr[++i]);
        }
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
    return true;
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
        if (c == '.' || c == ',') {
            if (i < 2 && TT_PYTHON >= 314) return -4;
            break;
        }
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

static bool tt_dt_parse_time(const char *s, int64_t n, int64_t *v, int64_t *aware, int64_t *off) {
    int64_t zone = n;
    for (int64_t i = 0; i < n; i++)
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
    if (tt_dt_hms(s + zone + 1, s + n, t) != 0) return false;
    int64_t seconds = t[0] * 3600 + t[1] * 60 + t[2];
    *off = seconds * TT_DT_US_SEC + (seconds == 0 && TT_PYTHON < 313 ? 0 : t[3]);
    if (s[zone] == '-') *off = -*off;
    return true;
}

static int tt_dt_split(const char *s, int64_t n) {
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

static char *tt_dt_iso_text(tt_str *s) {
    char *b = tt_alloc((size_t)tt_size(1, s->len, 1));
    memcpy(b, s->ptr, (size_t)s->len);
    b[s->len] = '\0';
    return b;
}

static void tt_dt_refuse(tt_text *t, int line) { tt_raise_text(TT_VALUE_ERROR, t, t->len, line); }

static void tt_dt_invalid(tt_str *s, int line) {
    tt_text t = {0};
    tt_text_put(&t, "Invalid isoformat string: ", 26);
    tt_path_repr(&t, s);
    tt_dt_refuse(&t, line);
}

static tt_N_date tt_dt_date_fromisoformat(tt_str *s, int line) {
    char *b = tt_dt_iso_text(s);
    int64_t y = 0, m = 0, d = 0;
    int digits = s->len > 10 ? 0 : s->len == 10 && b[4] != '-' ? 8 : (int)s->len;
    bool read = tt_dt_parse_date(b, digits, &y, &m, &d);
    tt_free(b);
    if (!read) {
        tt_dt_invalid(s, line);
        return (tt_N_date){1, 1, 1};
    }
    return tt_dt_date(y, m, d, line);
}

static tt_N_time tt_dt_time_fromisoformat(tt_str *s, int line) {
    char *b = tt_dt_iso_text(s);
    int64_t v[4], aware, off, marked = b[0] == 'T';
    bool read = tt_dt_parse_time(b + marked, s->len - marked, v, &aware, &off);
    tt_free(b);
    if (!read) {
        tt_dt_invalid(s, line);
        return (tt_N_time){0, 0, 0, 0, 0, 0, 0};
    }
    if (aware && !tt_dt_off_ok(off, line)) return (tt_N_time){0, 0, 0, 0, 0, 0, 0};
    return tt_dt_time(v[0], v[1], v[2], v[3], aware, off, 0, line);
}

static tt_N_datetime tt_dt_datetime_fromisoformat(tt_str *s, int line) {
    char *b = tt_dt_iso_text(s);
    int64_t y = 0, m = 0, d = 0, v[4] = {0, 0, 0, 0}, aware = 0, off = 0, n = s->len;
    int cut = n >= 7 ? tt_dt_split(b, n) : 0;
    bool ok = cut > 0 && cut <= n && tt_dt_parse_date(b, cut, &y, &m, &d);
    int64_t clock = ok && n > cut ? cut + tt_utf8_width((unsigned char)b[cut]) : n;
    if (ok && n > cut) ok = tt_dt_parse_time(b + clock, n - clock, v, &aware, &off);
    tt_free(b);
    if (!ok) {
        tt_dt_invalid(s, line);
        return tt_dt_nodatetime();
    }
    if (aware && !tt_dt_off_ok(off, line)) return tt_dt_nodatetime();
    return tt_dt_datetime(y, m, d, v[0], v[1], v[2], v[3], aware, off, 0, line);
}

typedef struct {
    char code;
    int least, most, lo, hi;
} tt_dt_field;

typedef struct {
    const char *stop, *end, *at, *zone;
    int64_t zone_len, pm, yday, twelve;
    tt_dt_parts r;
} tt_dt_scan;

static const char *const tt_dt_halves[2] = {"AM", "PM"};
static const tt_dt_field tt_dt_fields[10] = {
    {'Y', 4, 4, 0, 9999}, {'y', 2, 2, 0, 99}, {'m', 1, 2, 1, 12}, {'d', 1, 2, 1, 31}, {'H', 1, 2, 0, 23},
    {'I', 1, 2, 1, 12}, {'M', 1, 2, 0, 59}, {'S', 1, 2, 0, 61}, {'j', 1, 3, 1, 366}, {'f', 1, 6, 0, 999999},
};

static bool tt_dt_match(tt_dt_scan *s, const char *f, const char *p);

static uint32_t tt_dt_char(const char *p, int64_t *w) {
    *w = tt_utf8_width((unsigned char)*p);
    return tt_utf8_decode(p, *w);
}

static bool tt_dt_space_at(const char *p, int64_t *w) { return tt_is_space(tt_dt_char(p, w)); }

static uint32_t tt_dt_folded(uint32_t c) {
    int64_t rows = TT_LEN(tt_dt_letters) / 4, i = tt_lower_bound(tt_dt_letters + 1, rows, 4, c);
    const uint32_t *row = tt_dt_letters + 4 * i;
    return i < rows && c >= row[0] && (c - row[0]) % row[2] == 0 ? c + row[3] : c;
}

static bool tt_dt_name(const char **p, const char *end, const char *const *names, int count, bool abbreviated, int64_t *out) {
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

static void tt_dt_store(tt_dt_scan *s, char c, int64_t v, int digits) {
    switch (c) {
    case 'Y': s->r.year = v; break;
    case 'y': s->r.year = v + (v < 69 ? 2000 : 1900); break;
    case 'm': s->r.month = v; break;
    case 'd': s->r.day = v; break;
    case 'H': case 'I': s->r.hour = v; s->twelve = c == 'I'; break;
    case 'M': s->r.minute = v; break;
    case 'S': s->r.second = v; break;
    case 'j': s->yday = v; break;
    default:
        for (int i = digits; i < 6; i++) v *= 10;
        s->r.us = v;
    }
}

static bool tt_dt_match_number(tt_dt_scan *s, const tt_dt_field *k, const char *f, const char *p) {
    bool padded = k->code == 'd' && p < s->end && *p == ' ';
    p += padded;
    for (int n = padded ? 1 : k->most; n >= k->least; n--) {
        int64_t v;
        if (s->end - p < n || !tt_dt_digits(p, n, &v) || v < k->lo || v > k->hi) continue;
        tt_dt_store(s, k->code, v, n);
        if (tt_dt_match(s, f, p + n)) return true;
    }
    return false;
}

static bool tt_dt_match_name(tt_dt_scan *s, char c, const char *f, const char *p) {
    int64_t v = 0;
    if (c == 'p') return tt_dt_name(&p, s->end, tt_dt_halves, 2, false, &s->pm) && tt_dt_match(s, f, p);
    if (c == 'a' || c == 'A') return tt_dt_name(&p, s->end, tt_dt_days, 7, c == 'a', &v) && tt_dt_match(s, f, p);
    if (!tt_dt_name(&p, s->end, tt_dt_months, 12, c == 'b', &v)) return false;
    s->r.month = v + 1;
    return tt_dt_match(s, f, p);
}

static const char *tt_dt_sixtieth(const char *p, const char *end) {
    int64_t v;
    p += p < end && *p == ':';
    return end - p >= 2 && tt_dt_digits(p, 2, &v) && v < 60 ? p + 2 : NULL;
}

static bool tt_dt_match_offset(tt_dt_scan *s, const char *f, const char *p, const char *q) {
    s->zone = p;
    s->zone_len = q - p;
    return tt_dt_match(s, f, q);
}

static bool tt_dt_match_zone(tt_dt_scan *s, const char *f, const char *p) {
    int64_t v;
    if (p < s->end && *p == 'Z') return tt_dt_match_offset(s, f, p, p + 1);
    if (s->end - p < 3 || (*p != '+' && *p != '-') || !tt_dt_digits(p + 1, 2, &v)) return false;
    const char *minutes = tt_dt_sixtieth(p + 3, s->end);
    const char *seconds = minutes ? tt_dt_sixtieth(minutes, s->end) : NULL;
    if (seconds && seconds < s->end && *seconds == '.') {
        const char *q = seconds + 1;
        while (q < s->end && q < seconds + 7 && *q >= '0' && *q <= '9') q++;
        for (; q > seconds + 1; q--)
            if (tt_dt_match_offset(s, f, p, q)) return true;
    }
    if (seconds && tt_dt_match_offset(s, f, p, seconds)) return true;
    return minutes && tt_dt_match_offset(s, f, p, minutes);
}

static bool tt_dt_match_space(tt_dt_scan *s, const char *f, const char *p) {
    const char *q = p;
    int64_t w;
    while (f < s->stop && tt_dt_space_at(f, &w)) f += w;
    while (q < s->end && tt_dt_space_at(q, &w)) q += w;
    for (; q > p; q--)
        if ((q == s->end || ((unsigned char)*q & 0xC0) != 0x80) && tt_dt_match(s, f, q)) return true;
    return false;
}

static bool tt_dt_match_field(tt_dt_scan *s, char c, const char *f, const char *p) {
    for (int i = 0; i < 10; i++)
        if (tt_dt_fields[i].code == c) return tt_dt_match_number(s, &tt_dt_fields[i], f, p);
    return c == 'z' ? tt_dt_match_zone(s, f, p) : tt_dt_match_name(s, c, f, p);
}

static bool tt_dt_match(tt_dt_scan *s, const char *f, const char *p) {
    int64_t w, taken;
    for (; f < s->stop; f += w, p += taken) {
        uint32_t wanted = tt_dt_char(f, &w);
        if (tt_is_space(wanted)) return tt_dt_match_space(s, f, p);
        if (*f == '%' && f[1] != '%') return tt_dt_match_field(s, f[1], f + 2, p);
        if (p == s->end || tt_dt_folded(tt_dt_char(p, &taken)) != tt_dt_folded(wanted)) return false;
        f += *f == '%';
    }
    s->at = p;
    return true;
}

static void tt_dt_quoted(const char *head, const char *p, size_t n, const char *middle, tt_str *fmt, int line) {
    tt_text t = {0};
    tt_text_put(&t, head, strlen(head));
    tt_text_put(&t, p, n);
    tt_text_put(&t, middle, strlen(middle));
    if (fmt->len) tt_text_put(&t, fmt->ptr, (size_t)fmt->len);
    tt_text_put(&t, "'", 1);
    tt_dt_refuse(&t, line);
}

static void tt_dt_twice(char c, tt_str *fmt, int line) {
    char head[48];
    snprintf(head, sizeof head, "redefinition of group name '%c' in format '", c);
    tt_text t = {0};
    tt_text_put(&t, head, strlen(head));
    tt_text_put(&t, fmt->ptr, (size_t)fmt->len);
    tt_text_put(&t, "'", 1);
    tt_raise_whole(TT_EXCEPTION, &t, line);
}

static bool tt_dt_format_ok(tt_str *fmt, int line) {
    const char *stop = fmt->ptr + fmt->len, *again = NULL;
    bool seen[128] = {false};
    for (const char *f = fmt->ptr; f < stop; f++) {
        if (*f != '%') continue;
        if (++f == stop) {
            tt_dt_quoted("stray %", "", 0, " in format '", fmt, line);
            return false;
        }
        int64_t n;
        bool space = tt_dt_space_at(f, &n);
        if (n > 1 || !*f || !strchr("YymdHIMSjpbBaAfz%", *f)) {
            size_t shown = space ? 1 : (size_t)n;
            tt_dt_quoted("'", space ? "%" : f, shown, "' is a bad directive in format '", fmt, line);
            return false;
        }
        if (*f != '%' && seen[(unsigned char)*f] && !again) again = f;
        seen[(unsigned char)*f] = true;
    }
    if (again) tt_dt_twice(*again, fmt, line);
    return again == NULL;
}

static bool tt_dt_zone_put(tt_dt_scan *s, int line) {
    if (!s->zone) return true;
    const char *z = s->zone;
    int64_t len = s->zone_len, colon = len > 3 && z[3] == ':', at = 5 + colon, h = 0, mi = 0, sec = 0, us = 0;
    s->r.aware = 1;
    if (len == 1) return true;
    tt_dt_digits(z + 1, 2, &h);
    tt_dt_digits(z + 3 + colon, 2, &mi);
    if (len > at) {
        bool other = z[at] == ':';
        if (other != (colon != 0)) {
            char msg[80];
            if (colon) snprintf(msg, sizeof msg, "Inconsistent use of : in %.*s", (int)len, z);
            else snprintf(msg, sizeof msg, "invalid literal for int() with base 10: '%.2s'", z + at);
            tt_raise(TT_VALUE_ERROR, msg, line);
            return false;
        }
        at += 2 + colon;
        tt_dt_digits(z + at - 2, 2, &sec);
        for (int64_t i = at + 1; i < at + 7; i++) us = us * 10 + (i < len ? z[i] - '0' : 0);
    }
    int64_t off = (h * 3600 + mi * 60 + sec) * TT_DT_US_SEC + us;
    s->r.off = *z == '-' ? -off : off;
    return tt_dt_off_ok(s->r.off, line);
}

static void tt_dt_mismatch(tt_str *s, tt_str *fmt, const char *rest, int line) {
    tt_text t = {0};
    if (rest) {
        tt_text_put(&t, "unconverted data remains: ", 26);
        tt_text_put(&t, rest, (size_t)(s->ptr + s->len - rest));
    } else {
        tt_text_put(&t, "time data ", 10);
        tt_path_repr(&t, s);
        tt_text_put(&t, " does not match format ", 23);
        tt_path_repr(&t, fmt);
    }
    tt_dt_refuse(&t, line);
}

static tt_N_datetime tt_dt_datetime_strptime(tt_str *s, tt_str *fmt, int line) {
    tt_dt_scan scan = {.stop = fmt->ptr + fmt->len, .end = s->ptr + s->len, .r = {.year = 1900, .month = 1, .day = 1}};
    tt_dt_parts *r = &scan.r;
    if (!tt_dt_format_ok(fmt, line)) return tt_dt_nodatetime();
    bool ok = tt_dt_match(&scan, fmt->ptr, s->ptr);
    if (!ok || scan.at < scan.end) {
        tt_dt_mismatch(s, fmt, ok ? scan.at : NULL, line);
        return tt_dt_nodatetime();
    }
    if (!tt_dt_zone_put(&scan, line)) return tt_dt_nodatetime();
    if (scan.twelve) r->hour = r->hour % 12 + (scan.pm ? 12 : 0);
    if (scan.yday) {
        if (!tt_dt_date_ok(r->year, 1, 1, line)) return tt_dt_nodatetime();
        tt_dt_ord2ymd(tt_dt_before_year(r->year) + scan.yday, &r->year, &r->month, &r->day);
    }
    return tt_dt_datetime(r->year, r->month, r->day, r->hour, r->minute, r->second, r->us, r->aware, r->off, 0, line);
}
