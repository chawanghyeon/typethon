#include <strings.h>
#include <time.h>

#define TT_DT_US_SEC 1000000LL
#define TT_DT_US_DAY 86400000000LL
#define TT_DT_US_HOUR 3600000000LL
#define TT_DT_US_MINUTE 60000000LL
#define TT_DT_MAXORD 3652059LL
#define TT_DT_EPOCH_ORD 719163LL
#define TT_DT_EPOCH_US (TT_DT_EPOCH_ORD * TT_DT_US_DAY)
#define TT_DT_KEEP (-4611686018427387904LL)
#define TT_DT_FOLD_PROBE 86400LL

typedef __int128 tt_dt_wide;
typedef struct tt_N_date tt_N_date;
typedef struct tt_N_time tt_N_time;
typedef struct tt_N_datetime tt_N_datetime;
typedef struct tt_N_timedelta tt_N_timedelta;
typedef struct tt_N_timezone tt_N_timezone;
typedef struct tt_N_ZoneInfo tt_N_ZoneInfo;
typedef struct tt_N_IsoCalendarDate tt_N_IsoCalendarDate;
typedef struct tt_N_tzinfo tt_N_tzinfo;
struct tt_N_date { int64_t f0, f1, f2; };
struct tt_N_time { int64_t f0, f1, f2, f3, f4, f5, f6; };
struct tt_N_datetime { int64_t f0, f1, f2, f3, f4, f5, f6, f7, f8, f9, f10; };
struct tt_N_timedelta { int64_t f0, f1, f2; };
struct tt_N_timezone { int64_t f0; };
struct tt_N_ZoneInfo { int64_t f0; };
struct tt_N_IsoCalendarDate { int64_t f0, f1, f2; };
struct tt_N_tzinfo { int64_t f0, f1; };

static const int64_t tt_dt_dim[13] = {0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
static const int64_t tt_dt_dbm[13] = {0, 0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334};

static void tt_dt_fail(tt_error error, const char *head, long long v, const char *tail, int line) {
    char msg[160];
    snprintf(msg, sizeof msg, "%s%lld%s", head, v, tail);
    tt_raise(error, msg, line);
}

static void tt_dt_misfit(const char *rule, int64_t given, int line) {
    if (TT_PYTHON >= 314) tt_dt_fail(TT_VALUE_ERROR, rule, given, "", line);
    else tt_raise_str(TT_VALUE_ERROR, tt_str_view(rule, (int64_t)strlen(rule) - (int64_t)strlen(", not ")), line);
}

static void tt_dt_year_fail(int64_t y, int line) {
    if (TT_PYTHON >= 314) tt_dt_misfit("year must be in 1..9999, not ", y, line);
    else tt_dt_fail(TT_VALUE_ERROR, "year ", y, " is out of range", line);
}

static void tt_dt_iso_year_fail(int64_t y, int line) {
    if (TT_PYTHON >= 314) tt_dt_year_fail(y, line);
    else tt_dt_fail(TT_VALUE_ERROR, "Year is out of range: ", y, "", line);
}

static void tt_dt_day_fail(int64_t y, int64_t m, int64_t d, int64_t last, int line) {
    char msg[160];
    snprintf(msg, sizeof msg, "day %lld must be in range 1..%lld for month %lld in year %lld", (long long)d, (long long)last, (long long)m, (long long)y);
    tt_raise(TT_VALUE_ERROR, TT_PYTHON >= 314 ? msg : "day is out of range for month", line);
}

static void tt_dt_out_of_range(int line) { tt_raise(TT_OVERFLOW_ERROR, "date value out of range", line); }
static void tt_dt_too_big(int line) { tt_raise(TT_OVERFLOW_ERROR, "Python int too large to convert to C int", line); }
static void tt_dt_zero_div(int line) { tt_raise(TT_ZERO_DIVISION_ERROR, "division by zero", line); }
static void tt_dt_zero_mod(int line) { tt_raise(TT_ZERO_DIVISION_ERROR, TT_PYTHON >= 314 ? "division by zero" : "integer division or modulo by zero", line); }
static tt_N_datetime tt_dt_nodatetime(void) { return (tt_N_datetime){1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0}; }
static tt_N_datetime tt_dt_settled(tt_N_datetime a);

static tt_dt_wide tt_dt_wdiv(tt_dt_wide a, tt_dt_wide b) {
    tt_dt_wide q = a / b;
    if (a % b != 0 && ((a < 0) != (b < 0))) q--;
    return q;
}

static tt_dt_wide tt_dt_wmod(tt_dt_wide a, tt_dt_wide b) { return a - tt_dt_wdiv(a, b) * b; }

static tt_dt_wide tt_dt_wround(tt_dt_wide a, tt_dt_wide b) {
    tt_dt_wide q = tt_dt_wdiv(a, b), r = (a - q * b) * 2;
    bool above = b > 0 ? r > b : r < b;
    if (above || (r == b && (q & 1))) q++;
    return q;
}

static long long tt_dt_clamp(tt_dt_wide v) {
    return v > INT64_MAX ? INT64_MAX : v < INT64_MIN ? INT64_MIN : (long long)v;
}

static bool tt_dt_leap(int64_t y) { return y % 4 == 0 && (y % 100 != 0 || y % 400 == 0); }
static int64_t tt_dt_days_in(int64_t y, int64_t m) { return m == 2 && tt_dt_leap(y) ? 29 : tt_dt_dim[m]; }

static int64_t tt_dt_before_year(int64_t y) {
    int64_t p = y - 1;
    return p * 365 + p / 4 - p / 100 + p / 400;
}

static int64_t tt_dt_ymd2ord(int64_t y, int64_t m, int64_t d) {
    return tt_dt_before_year(y) + tt_dt_dbm[m] + (m > 2 && tt_dt_leap(y)) + d;
}

static void tt_dt_ord2ymd(int64_t n, int64_t *y, int64_t *m, int64_t *d) {
    n -= 1;
    int64_t n400 = n / 146097 - (n % 146097 < 0);
    n -= n400 * 146097;
    int64_t n100 = n / 36524;
    n %= 36524;
    int64_t n4 = n / 1461;
    n %= 1461;
    int64_t n1 = n / 365;
    n %= 365;
    *y = n400 * 400 + 1 + n100 * 100 + n4 * 4 + n1;
    if (n1 == 4 || n100 == 4) {
        *y -= 1;
        *m = 12;
        *d = 31;
        return;
    }
    bool leap = n1 == 3 && (n4 != 24 || n100 == 3);
    int64_t month = (n + 50) >> 5;
    int64_t before = tt_dt_dbm[month] + (month > 2 && leap);
    if (before > n) {
        month--;
        before -= tt_dt_dim[month] + (month == 2 && leap);
    }
    *m = month;
    *d = n - before + 1;
}

static int64_t tt_dt_week1_monday(int64_t year) {
    int64_t first = tt_dt_ymd2ord(year, 1, 1), weekday = (first + 6) % 7, monday = first - weekday;
    return weekday > 3 ? monday + 7 : monday;
}

static bool tt_dt_date_ok(int64_t y, int64_t m, int64_t d, int line) {
    if (y < 1 || y > 9999) tt_dt_year_fail(y, line);
    else if (m < 1 || m > 12) tt_dt_misfit("month must be in 1..12, not ", m, line);
    else if (d < 1 || d > tt_dt_days_in(y, m)) tt_dt_day_fail(y, m, d, tt_dt_days_in(y, m), line);
    else return true;
    return false;
}

static bool tt_dt_clock_ok(int64_t h, int64_t mi, int64_t s, int64_t us, int64_t fold, int line) {
    if (h < 0 || h > 23) tt_dt_misfit("hour must be in 0..23, not ", h, line);
    else if (mi < 0 || mi > 59) tt_dt_misfit("minute must be in 0..59, not ", mi, line);
    else if (s < 0 || s > 59) tt_dt_misfit("second must be in 0..59, not ", s, line);
    else if (us < 0 || us > 999999) tt_dt_misfit("microsecond must be in 0..999999, not ", us, line);
    else if (fold != 0 && fold != 1) tt_dt_misfit("fold must be either 0 or 1, not ", fold, line);
    else return true;
    return false;
}

static bool tt_dt_ord_ok(int64_t n, int line) {
    if (n >= 1 && n <= TT_DT_MAXORD) return true;
    tt_dt_out_of_range(line);
    return false;
}

static tt_dt_wide tt_dt_td_us(tt_N_timedelta t) {
    return (tt_dt_wide)t.f0 * TT_DT_US_DAY + (tt_dt_wide)t.f1 * TT_DT_US_SEC + t.f2;
}

__attribute__((noinline, cold)) static void tt_dt_too_long(tt_dt_wide days, int line) {
    if (days < INT32_MIN || days > INT32_MAX) tt_dt_too_big(line);
    else tt_dt_fail(TT_OVERFLOW_ERROR, "days=", tt_dt_clamp(days), "; must have magnitude <= 999999999", line);
}

static tt_N_timedelta tt_dt_td_wide(tt_dt_wide us, int line) {
    tt_dt_wide days = tt_dt_wdiv(us, TT_DT_US_DAY), rest = us - days * TT_DT_US_DAY;
    if (days < -999999999 || days > 999999999) {
        tt_dt_too_long(days, line);
        return (tt_N_timedelta){0, 0, 0};
    }
    return (tt_N_timedelta){(int64_t)days, (int64_t)(rest / TT_DT_US_SEC), (int64_t)(rest % TT_DT_US_SEC)};
}

static int tt_dt_td_repr_text(char *b, size_t n, tt_N_timedelta t) {
    int k = snprintf(b, n, "datetime.timedelta(");
    const char *sep = "";
    if (t.f0) {
        k += snprintf(b + k, n - (size_t)k, "days=%lld", (long long)t.f0);
        sep = ", ";
    }
    if (t.f1) {
        k += snprintf(b + k, n - (size_t)k, "%sseconds=%lld", sep, (long long)t.f1);
        sep = ", ";
    }
    if (t.f2) {
        k += snprintf(b + k, n - (size_t)k, "%smicroseconds=%lld", sep, (long long)t.f2);
        sep = ", ";
    }
    if (!*sep) k += snprintf(b + k, n - (size_t)k, "0");
    return k + snprintf(b + k, n - (size_t)k, ")");
}

static bool tt_dt_off_ok(tt_dt_wide off, int line) {
    if (off > -TT_DT_US_DAY && off < TT_DT_US_DAY) return true;
    char rep[160], msg[320];
    tt_dt_td_repr_text(rep, sizeof rep, tt_dt_td_wide(off, line));
    snprintf(msg, sizeof msg, "offset must be a timedelta strictly between -timedelta(hours=24) and timedelta(hours=24), not %s.", rep);
    tt_raise(TT_VALUE_ERROR, msg, line);
    return false;
}

static tt_N_date tt_dt_date(int64_t y, int64_t m, int64_t d, int line) {
    tt_N_date r = {1, 1, 1};
    if (tt_dt_date_ok(y, m, d, line)) r = (tt_N_date){y, m, d};
    return r;
}

static tt_N_time tt_dt_time(int64_t h, int64_t mi, int64_t s, int64_t us, int64_t aware, int64_t off, int64_t fold, int line) {
    tt_N_time r = {0, 0, 0, 0, 0, 0, 0};
    if (tt_dt_clock_ok(h, mi, s, us, fold, line)) r = (tt_N_time){h, mi, s, us, fold, aware, off};
    return r;
}

static tt_N_datetime tt_dt_datetime(int64_t y, int64_t m, int64_t d, int64_t h, int64_t mi, int64_t s, int64_t us, int64_t mode, int64_t value, int64_t fold, int line) {
    tt_N_datetime r = tt_dt_nodatetime();
    if (tt_dt_date_ok(y, m, d, line) && tt_dt_clock_ok(h, mi, s, us, fold, line)) r = (tt_N_datetime){y, m, d, h, mi, s, us, fold, mode != 0, mode == 1 ? value : 0, mode == 2 ? value : 0};
    return tt_dt_settled(r);
}

static tt_dt_wide tt_dt_td_sum(int64_t d, int64_t s, int64_t us, int64_t ms, int64_t mi, int64_t h, int64_t w) {
    tt_dt_wide t = (tt_dt_wide)us + (tt_dt_wide)ms * 1000 + (tt_dt_wide)s * TT_DT_US_SEC;
    t += (tt_dt_wide)mi * TT_DT_US_MINUTE + (tt_dt_wide)h * TT_DT_US_HOUR + (tt_dt_wide)d * TT_DT_US_DAY;
    return t + (tt_dt_wide)w * 7 * TT_DT_US_DAY;
}

static tt_N_timedelta tt_dt_timedelta(int64_t d, int64_t s, int64_t us, int64_t ms, int64_t mi, int64_t h, int64_t w, int line) {
    return tt_dt_td_wide(tt_dt_td_sum(d, s, us, ms, mi, h, w), line);
}

static bool tt_dt_accum(tt_dt_wide *sum, double *left, double num, double factor, int line) {
    if (!isfinite(num)) {
        if (isnan(num)) tt_raise(TT_VALUE_ERROR, "cannot convert float NaN to integer", line);
        else tt_raise(TT_OVERFLOW_ERROR, "cannot convert float infinity to integer", line);
        return false;
    }
    double whole, frac = modf(num, &whole);
    if (fabs(whole) >= 1e24) {
        tt_dt_too_big(line);
        return false;
    }
    *sum += (tt_dt_wide)whole * (tt_dt_wide)factor;
    if (frac != 0.0) {
        double scaled, rest = modf(factor * frac, &scaled);
        *sum += (tt_dt_wide)scaled;
        *left += rest;
    }
    return true;
}

static tt_N_timedelta tt_dt_timedelta_f(tt_dt_wide sum, double d, double s, double us, double ms, double mi, double h, double w, int line) {
    double left = 0.0;
    const double nums[7] = {us, ms, s, mi, h, d, w};
    const double factors[7] = {1.0, 1000.0, 1e6, 6e7, 3.6e9, 8.64e10, 6.048e11};
    for (int i = 0; i < 7; i++)
        if (!tt_dt_accum(&sum, &left, nums[i], factors[i], line)) return (tt_N_timedelta){0, 0, 0};
    if (left != 0.0) {
        double whole = round(left);
        if (fabs(whole - left) == 0.5) {
            double odd = (double)(sum & 1);
            whole = 2.0 * round((left + odd) / 2.0) - odd;
        }
        sum += (tt_dt_wide)whole;
    }
    return tt_dt_td_wide(sum, line);
}

static tt_N_timezone tt_dt_timezone(tt_N_timedelta off, int line) {
    tt_dt_wide us = tt_dt_td_us(off);
    tt_N_timezone r = {0};
    if (tt_dt_off_ok(us, line)) r.f0 = (int64_t)us;
    return r;
}

static tt_N_timezone tt_dt_timezone_utc(int line) { return (tt_N_timezone){0}; }
static tt_N_date tt_dt_date_min(int line) { return (tt_N_date){1, 1, 1}; }
static tt_N_date tt_dt_date_max(int line) { return (tt_N_date){9999, 12, 31}; }
static tt_N_datetime tt_dt_datetime_min(int line) { return tt_dt_nodatetime(); }
static tt_N_datetime tt_dt_datetime_max(int line) { return (tt_N_datetime){9999, 12, 31, 23, 59, 59, 999999, 0, 0, 0, 0}; }
static tt_N_time tt_dt_time_min(int line) { return (tt_N_time){0, 0, 0, 0, 0, 0, 0}; }
static tt_N_time tt_dt_time_max(int line) { return (tt_N_time){23, 59, 59, 999999, 0, 0, 0}; }
static tt_N_timedelta tt_dt_timedelta_min(int line) { return (tt_N_timedelta){-999999999, 0, 0}; }
static tt_N_timedelta tt_dt_timedelta_max(int line) { return (tt_N_timedelta){999999999, 86399, 999999}; }
static tt_N_timedelta tt_dt_timedelta_resolution(int line) { return (tt_N_timedelta){0, 0, 1}; }

static int64_t tt_dt_tod(int64_t h, int64_t mi, int64_t s, int64_t us) {
    return ((h * 60 + mi) * 60 + s) * TT_DT_US_SEC + us;
}

static int64_t tt_dt_local_key(const tt_N_datetime *a) {
    return tt_dt_ymd2ord(a->f0, a->f1, a->f2) * TT_DT_US_DAY + tt_dt_tod(a->f3, a->f4, a->f5, a->f6);
}

static int64_t tt_dt_utc_key(const tt_N_datetime *a) { return tt_dt_local_key(a) - (a->f8 ? a->f9 : 0); }
static int64_t tt_dt_time_key(const tt_N_time *a) {
    int64_t seconds = a->f5 ? tt_floordiv(a->f6, TT_DT_US_SEC) : 0;
    return tt_dt_tod(a->f0, a->f1, a->f2 - seconds, a->f3);
}

static int64_t tt_dt_wall_secs(const tt_N_datetime *a) { return tt_floordiv(tt_dt_local_key(a) - TT_DT_EPOCH_US, TT_DT_US_SEC); }
static const tt_zi_tti *tt_dt_tti(const tt_N_datetime *a, int64_t fold) { return tt_zi_lookup(a->f10, tt_dt_wall_secs(a), a->f0, fold); }
static int64_t tt_dt_zone_us(const tt_N_datetime *a, int64_t fold) { return tt_dt_tti(a, fold)->utcoff * TT_DT_US_SEC; }
static bool tt_dt_same_zone(const tt_N_datetime *a, const tt_N_datetime *b) { return a->f10 != 0 && a->f10 == b->f10; }
static bool tt_dt_flips(const tt_N_datetime *a) { return a->f10 != 0 && tt_dt_zone_us(a, 0) != tt_dt_zone_us(a, 1); }

static tt_N_datetime tt_dt_settled(tt_N_datetime a) {
    if (a.f10) a.f9 = tt_dt_zone_us(&a, a.f7);
    return a;
}

static int64_t tt_dt_pair_key(const tt_N_datetime *a, const tt_N_datetime *b) { return tt_dt_same_zone(a, b) ? tt_dt_local_key(a) : tt_dt_utc_key(a); }

static int tt_dt_lex(const int64_t *a, const int64_t *b, int n) {
    for (int i = 0; i < n; i++)
        if (a[i] != b[i]) return a[i] < b[i] ? -1 : 1;
    return 0;
}

static int64_t tt_dt_hash_ints(const int64_t *p, int n) {
    uint64_t acc = 0x345678ULL;
    for (int i = 0; i < n; i++) acc = (acc * 1000003ULL) ^ (uint64_t)tt_pyhash_int(p[i]);
    return (int64_t)(acc == UINT64_MAX ? 1 : acc);
}

static int tt_dt_cmp_date(tt_N_date *a, tt_N_date *b, int line) { return tt_dt_lex(&a->f0, &b->f0, 3); }
static int tt_dt_cmp_timedelta(tt_N_timedelta *a, tt_N_timedelta *b, int line) { return tt_dt_lex(&a->f0, &b->f0, 3); }
static int tt_dt_cmp_IsoCalendarDate(tt_N_IsoCalendarDate *a, tt_N_IsoCalendarDate *b, int line) { return tt_dt_lex(&a->f0, &b->f0, 3); }
static int tt_dt_cmp_timezone(tt_N_timezone *a, tt_N_timezone *b, int line) { return tt_dt_lex(&a->f0, &b->f0, 1); }
static int tt_dt_cmp_ZoneInfo(tt_N_ZoneInfo *a, tt_N_ZoneInfo *b, int line) { return tt_dt_lex(&a->f0, &b->f0, 1); }

static const tt_zone *tt_dt_tz_zone(const tt_N_tzinfo *a) { return a->f0 == 2 ? tt_zi_zone(a->f1) : NULL; }

static tt_N_tzinfo tt_dt_nameless(const tt_N_tzinfo *a) {
    const tt_zone *z = tt_dt_tz_zone(a);
    return tt_zi_local(z) ? (tt_N_tzinfo){1, z->after.std.utcoff * TT_DT_US_SEC} : *a;
}

static int tt_dt_cmp_tzinfo(tt_N_tzinfo *a, tt_N_tzinfo *b, int line) {
    tt_N_tzinfo x = tt_dt_nameless(a), y = tt_dt_nameless(b);
    return tt_dt_lex(&x.f0, &y.f0, 2);
}

static int64_t tt_dt_hash_tzinfo(tt_N_tzinfo *a) {
    tt_N_tzinfo x = tt_dt_nameless(a);
    return tt_dt_hash_ints(&x.f1, 1);
}

static int tt_dt_cmp_datetime(tt_N_datetime *a, tt_N_datetime *b, int line) {
    if (a->f8 != b->f8) {
        tt_raise(TT_TYPE_ERROR, "can't compare offset-naive and offset-aware datetimes", line);
        return 0;
    }
    int64_t x = tt_dt_pair_key(a, b), y = tt_dt_pair_key(b, a);
    return (x > y) - (x < y);
}

static int tt_dt_cmp_time(tt_N_time *a, tt_N_time *b, int line) {
    if (a->f5 != b->f5) {
        tt_raise(TT_TYPE_ERROR, "can't compare offset-naive and offset-aware times", line);
        return 0;
    }
    int64_t x = tt_dt_time_key(a), y = tt_dt_time_key(b);
    return (x > y) - (x < y);
}

static bool tt_dt_same_datetime(tt_N_datetime *a, tt_N_datetime *b) {
    if (a->f8 != b->f8) return false;
    if (tt_dt_same_zone(a, b)) return tt_dt_local_key(a) == tt_dt_local_key(b);
    return !tt_dt_flips(a) && !tt_dt_flips(b) && tt_dt_utc_key(a) == tt_dt_utc_key(b);
}

static bool tt_dt_same_time(tt_N_time *a, tt_N_time *b) { return a->f5 == b->f5 && tt_dt_time_key(a) == tt_dt_time_key(b); }
static bool tt_dt_same_plain(const int64_t *a, const int64_t *b, int n) { return tt_dt_lex(a, b, n) == 0; }
static int64_t tt_dt_hash_datetime(tt_N_datetime *a) {
    int64_t k = a->f10 ? tt_dt_local_key(a) - tt_dt_zone_us(a, 0) : tt_dt_utc_key(a);
    return tt_dt_hash_ints(&k, 1);
}
static int64_t tt_dt_hash_time(tt_N_time *a) {
    int64_t k = tt_dt_tod(a->f0, a->f1, a->f2, a->f3) - (a->f5 ? a->f6 : 0);
    return tt_dt_hash_ints(&k, 1);
}

#define TT_DT_ORDERED(T) \
    static bool tt_dt_lt_##T(tt_N_##T a, tt_N_##T b, int line) { return tt_dt_cmp_##T(&a, &b, line) < 0; } \
    static bool tt_dt_le_##T(tt_N_##T a, tt_N_##T b, int line) { return tt_dt_cmp_##T(&a, &b, line) <= 0; } \
    static bool tt_dt_gt_##T(tt_N_##T a, tt_N_##T b, int line) { return tt_dt_cmp_##T(&a, &b, line) > 0; } \
    static bool tt_dt_ge_##T(tt_N_##T a, tt_N_##T b, int line) { return tt_dt_cmp_##T(&a, &b, line) >= 0; } \
    static tt_N_##T tt_dt_min_##T(tt_N_##T a, tt_N_##T b, int line) { return tt_dt_cmp_##T(&b, &a, line) < 0 ? b : a; } \
    static tt_N_##T tt_dt_max_##T(tt_N_##T a, tt_N_##T b, int line) { return tt_dt_cmp_##T(&a, &b, line) < 0 ? b : a; }

#define TT_DT_TYPED(T, SAME, HASH) \
    static bool tt_eq_N_##T(tt_N_##T *a, tt_N_##T *b) { return SAME; } \
    static bool tt_cmp_N_##T(tt_N_##T *a, tt_N_##T *b, tt_op op) { return tt_order(tt_dt_cmp_##T(a, b, 0), op); } \
    static bool tt_lt_N_##T(tt_N_##T *a, tt_N_##T *b) { return tt_dt_cmp_##T(a, b, 0) < 0; } \
    static int64_t tt_pyhash_N_##T(tt_N_##T *a) { return HASH; }

TT_DT_ORDERED(date)
TT_DT_ORDERED(time)
TT_DT_ORDERED(datetime)
TT_DT_ORDERED(timedelta)
TT_DT_TYPED(date, tt_dt_same_plain(&a->f0, &b->f0, 3), tt_dt_hash_ints(&a->f0, 3))
TT_DT_TYPED(time, tt_dt_same_time(a, b), tt_dt_hash_time(a))
TT_DT_TYPED(datetime, tt_dt_same_datetime(a, b), tt_dt_hash_datetime(a))
TT_DT_TYPED(timedelta, tt_dt_same_plain(&a->f0, &b->f0, 3), tt_dt_hash_ints(&a->f0, 3))
TT_DT_TYPED(timezone, a->f0 == b->f0, tt_dt_hash_ints(&a->f0, 1))
TT_DT_TYPED(ZoneInfo, a->f0 == b->f0, tt_dt_hash_ints(&a->f0, 1))
TT_DT_TYPED(tzinfo, tt_dt_cmp_tzinfo(a, b, 0) == 0, tt_dt_hash_tzinfo(a))
TT_DT_TYPED(IsoCalendarDate, tt_dt_same_plain(&a->f0, &b->f0, 3), tt_dt_hash_ints(&a->f0, 3))

static tt_N_date tt_dt_date_of_ord(int64_t n) {
    tt_N_date r;
    tt_dt_ord2ymd(n, &r.f0, &r.f1, &r.f2);
    return r;
}

static tt_N_date tt_dt_date_fromordinal(int64_t n, int line) {
    if (n < 1) tt_raise(TT_VALUE_ERROR, "ordinal must be >= 1", line);
    else if (n > TT_DT_MAXORD) tt_dt_year_fail(tt_dt_date_of_ord(n).f0, line);
    else return tt_dt_date_of_ord(n);
    return (tt_N_date){1, 1, 1};
}

static tt_N_datetime tt_dt_datetime_fromordinal(int64_t n, int line) {
    tt_N_date d = tt_dt_date_fromordinal(n, line);
    return (tt_N_datetime){d.f0, d.f1, d.f2, 0, 0, 0, 0, 0, 0, 0, 0};
}

static int64_t tt_dt_date_toordinal(tt_N_date d, int line) { return tt_dt_ymd2ord(d.f0, d.f1, d.f2); }
static int64_t tt_dt_datetime_toordinal(tt_N_datetime d, int line) { return tt_dt_ymd2ord(d.f0, d.f1, d.f2); }
static int64_t tt_dt_date_weekday(tt_N_date d, int line) { return (tt_dt_date_toordinal(d, 0) + 6) % 7; }
static int64_t tt_dt_datetime_weekday(tt_N_datetime d, int line) { return (tt_dt_datetime_toordinal(d, 0) + 6) % 7; }
static int64_t tt_dt_date_isoweekday(tt_N_date d, int line) { return tt_dt_date_toordinal(d, 0) % 7 ? tt_dt_date_toordinal(d, 0) % 7 : 7; }

static int64_t tt_dt_datetime_isoweekday(tt_N_datetime d, int line) {
    int64_t n = tt_dt_datetime_toordinal(d, 0) % 7;
    return n ? n : 7;
}

static tt_N_IsoCalendarDate tt_dt_iso_of(int64_t y, int64_t m, int64_t d) {
    int64_t today = tt_dt_ymd2ord(y, m, d), monday = tt_dt_week1_monday(y);
    int64_t week = tt_floordiv(today - monday, 7), day = tt_mod(today - monday, 7);
    if (week < 0) {
        y -= 1;
        monday = tt_dt_week1_monday(y);
        week = tt_floordiv(today - monday, 7);
        day = tt_mod(today - monday, 7);
    } else if (week >= 52 && today >= tt_dt_week1_monday(y + 1)) {
        y += 1;
        week = 0;
    }
    return (tt_N_IsoCalendarDate){y, week + 1, day + 1};
}

static tt_N_IsoCalendarDate tt_dt_date_isocalendar(tt_N_date d, int line) { return tt_dt_iso_of(d.f0, d.f1, d.f2); }
static tt_N_IsoCalendarDate tt_dt_datetime_isocalendar(tt_N_datetime d, int line) { return tt_dt_iso_of(d.f0, d.f1, d.f2); }

static tt_N_date tt_dt_date_fromisocalendar(int64_t year, int64_t week, int64_t day, int line) {
    if (year < INT32_MIN || year > INT32_MAX || week < INT32_MIN || week > INT32_MAX || day < INT32_MIN || day > INT32_MAX)
        tt_raise(TT_VALUE_ERROR, "ISO calendar component out of range", line);
    else if (year < 1 || year > 9999) tt_dt_iso_year_fail(year, line);
    else if (week < 1 || week > 53 || (week == 53 && tt_dt_iso_of(year, 12, 28).f1 != 53))
        tt_dt_fail(TT_VALUE_ERROR, "Invalid week: ", week, "", line);
    else if (day < 1 || day > 7) tt_dt_fail(TT_VALUE_ERROR, TT_PYTHON >= 314 ? "Invalid weekday: " : "Invalid day: ", day, " (range is [1, 7])", line);
    else {
        int64_t y, m, d;
        tt_dt_ord2ymd(tt_dt_week1_monday(year) + (week - 1) * 7 + (day - 1), &y, &m, &d);
        return tt_dt_date(y, m, d, line);
    }
    return (tt_N_date){1, 1, 1};
}

static tt_N_date tt_dt_shift_date(tt_N_date d, int64_t days, int line) {
    int64_t n = tt_dt_date_toordinal(d, 0) + days;
    return tt_dt_ord_ok(n, line) ? tt_dt_date_of_ord(n) : d;
}

static tt_N_date tt_dt_add_date_timedelta(tt_N_date d, tt_N_timedelta t, int line) { return tt_dt_shift_date(d, t.f0, line); }
static tt_N_date tt_dt_add_timedelta_date(tt_N_timedelta t, tt_N_date d, int line) { return tt_dt_shift_date(d, t.f0, line); }
static tt_N_date tt_dt_sub_date_timedelta(tt_N_date d, tt_N_timedelta t, int line) { return tt_dt_shift_date(d, -t.f0, line); }

static tt_N_timedelta tt_dt_sub_date_date(tt_N_date a, tt_N_date b, int line) {
    return tt_dt_td_wide((tt_dt_wide)(tt_dt_date_toordinal(a, 0) - tt_dt_date_toordinal(b, 0)) * TT_DT_US_DAY, line);
}

static tt_N_datetime tt_dt_from_epoch_us(int64_t us, int64_t aware, int64_t off, int line) {
    tt_N_datetime r = tt_dt_nodatetime();
    int64_t days = tt_floordiv(us, TT_DT_US_DAY), tod = us - days * TT_DT_US_DAY;
    if (!tt_dt_ord_ok(days + TT_DT_EPOCH_ORD, line)) return r;
    tt_dt_ord2ymd(days + TT_DT_EPOCH_ORD, &r.f0, &r.f1, &r.f2);
    r.f3 = tod / TT_DT_US_HOUR;
    r.f4 = tod / TT_DT_US_MINUTE % 60;
    r.f5 = tod / TT_DT_US_SEC % 60;
    r.f6 = tod % TT_DT_US_SEC;
    r.f8 = aware;
    r.f9 = off;
    return r;
}

static tt_N_datetime tt_dt_shift_datetime(tt_N_datetime a, tt_dt_wide us, int line) {
    tt_dt_wide total = (tt_dt_wide)tt_dt_local_key(&a) + us;
    if (total < TT_DT_US_DAY || total >= (tt_dt_wide)(TT_DT_MAXORD + 1) * TT_DT_US_DAY) {
        tt_dt_out_of_range(line);
        return a;
    }
    tt_N_datetime r = tt_dt_from_epoch_us((int64_t)total - TT_DT_EPOCH_US, a.f8, a.f9, line);
    r.f10 = a.f10;
    return tt_dt_settled(r);
}

static tt_N_datetime tt_dt_add_datetime_timedelta(tt_N_datetime a, tt_N_timedelta t, int line) { return tt_dt_shift_datetime(a, tt_dt_td_us(t), line); }
static tt_N_datetime tt_dt_add_timedelta_datetime(tt_N_timedelta t, tt_N_datetime a, int line) { return tt_dt_shift_datetime(a, tt_dt_td_us(t), line); }
static tt_N_datetime tt_dt_sub_datetime_timedelta(tt_N_datetime a, tt_N_timedelta t, int line) { return tt_dt_shift_datetime(a, -tt_dt_td_us(t), line); }

static tt_N_timedelta tt_dt_sub_datetime_datetime(tt_N_datetime a, tt_N_datetime b, int line) {
    if (a.f8 != b.f8) {
        tt_raise(TT_TYPE_ERROR, "can't subtract offset-naive and offset-aware datetimes", line);
        return (tt_N_timedelta){0, 0, 0};
    }
    return tt_dt_td_wide((tt_dt_wide)tt_dt_pair_key(&a, &b) - tt_dt_pair_key(&b, &a), line);
}

static tt_N_timedelta tt_dt_add_timedelta_timedelta(tt_N_timedelta a, tt_N_timedelta b, int line) { return tt_dt_td_wide(tt_dt_td_us(a) + tt_dt_td_us(b), line); }
static void tt_sum_step_N_timedelta(tt_N_timedelta *acc, tt_N_timedelta x, int line) { *acc = tt_dt_add_timedelta_timedelta(*acc, x, line); }
static tt_N_timedelta tt_dt_sub_timedelta_timedelta(tt_N_timedelta a, tt_N_timedelta b, int line) { return tt_dt_td_wide(tt_dt_td_us(a) - tt_dt_td_us(b), line); }
static tt_N_timedelta tt_dt_neg_timedelta(tt_N_timedelta a, int line) { return tt_dt_td_wide(-tt_dt_td_us(a), line); }
static tt_N_timedelta tt_dt_pos_timedelta(tt_N_timedelta a, int line) { return a; }
static tt_N_timedelta tt_dt_abs_timedelta(tt_N_timedelta a, int line) { return a.f0 < 0 ? tt_dt_neg_timedelta(a, line) : a; }

static bool tt_dt_wide_mul(tt_dt_wide a, tt_dt_wide b, tt_dt_wide *out) {
    tt_dt_wide x = a < 0 ? -a : a, y = b < 0 ? -b : b;
    if (y != 0 && x > ((tt_dt_wide)1 << 120) / y) return false;
    *out = a * b;
    return true;
}

static tt_N_timedelta tt_dt_mul_timedelta_int(tt_N_timedelta a, int64_t n, int line) {
    tt_dt_wide r;
    if (!tt_dt_wide_mul(tt_dt_td_us(a), (tt_dt_wide)n, &r)) {
        tt_dt_too_big(line);
        return (tt_N_timedelta){0, 0, 0};
    }
    return tt_dt_td_wide(r, line);
}

static tt_N_timedelta tt_dt_mul_int_timedelta(int64_t n, tt_N_timedelta a, int line) { return tt_dt_mul_timedelta_int(a, n, line); }

static bool tt_dt_ratio(double f, int64_t *mant, int *exp, int line) {
    if (!isfinite(f)) {
        if (isnan(f)) tt_raise(TT_VALUE_ERROR, "cannot convert NaN to integer ratio", line);
        else tt_raise(TT_OVERFLOW_ERROR, "cannot convert Infinity to integer ratio", line);
        return false;
    }
    *mant = (int64_t)ldexp(frexp(f, exp), 53);
    *exp -= 53;
    return true;
}

static tt_N_timedelta tt_dt_mul_timedelta_float(tt_N_timedelta a, double f, int line) {
    int64_t mant;
    int e;
    tt_dt_wide n = tt_dt_td_us(a), r;
    if (!tt_dt_ratio(f, &mant, &e, line)) return (tt_N_timedelta){0, 0, 0};
    if (!tt_dt_wide_mul(n, (tt_dt_wide)mant, &r)) r = 0, e = 1000;
    if (e >= 0) {
        tt_dt_wide scale = e > 100 ? 0 : (tt_dt_wide)1 << e;
        if (e == 1000 || (r != 0 && (scale == 0 || !tt_dt_wide_mul(r, scale, &r)))) {
            tt_dt_too_big(line);
            return (tt_N_timedelta){0, 0, 0};
        }
        return tt_dt_td_wide(r, line);
    }
    return tt_dt_td_wide(-e > 120 ? 0 : tt_dt_wround(r, (tt_dt_wide)1 << -e), line);
}

static tt_N_timedelta tt_dt_mul_float_timedelta(double f, tt_N_timedelta a, int line) { return tt_dt_mul_timedelta_float(a, f, line); }

static tt_N_timedelta tt_dt_truediv_timedelta_int(tt_N_timedelta a, int64_t n, int line) {
    if (n == 0) {
        tt_dt_zero_div(line);
        return a;
    }
    return tt_dt_td_wide(tt_dt_wround(tt_dt_td_us(a), n), line);
}

static bool tt_dt_scaled_down(tt_dt_wide n, int64_t mant, int shift, tt_dt_wide *out) {
    tt_dt_wide top = n < 0 ? -n : n, m = mant < 0 ? -(tt_dt_wide)mant : mant, q = top / m, rest = top % m;
    for (int k = 0; k < shift; k++) {
        rest *= 2;
        q = 2 * q + (rest >= m);
        if (rest >= m) rest -= m;
        if (q > (tt_dt_wide)1 << 80) return false;
    }
    q += rest * 2 > m || (rest * 2 == m && (q & 1));
    *out = (n < 0) != (mant < 0) ? -q : q;
    return true;
}

static tt_N_timedelta tt_dt_truediv_timedelta_float(tt_N_timedelta a, double f, int line) {
    int64_t mant;
    int e;
    if (f == 0.0) {
        tt_dt_zero_div(line);
        return a;
    }
    if (!tt_dt_ratio(f, &mant, &e, line)) return a;
    tt_dt_wide us = tt_dt_td_us(a);
    if (e >= 0) return tt_dt_td_wide(e > 60 ? 0 : tt_dt_wround(us, mant * ((tt_dt_wide)1 << e)), line);
    if (tt_dt_scaled_down(us, mant, -e, &us)) return tt_dt_td_wide(us, line);
    tt_dt_too_big(line);
    return a;
}

static double tt_dt_quotient(tt_dt_wide a, tt_dt_wide b) {
    unsigned __int128 top = (unsigned __int128)(a < 0 ? -a : a), low = (unsigned __int128)(b < 0 ? -b : b);
    int shift = 0;
    if (top == 0) return b < 0 ? -0.0 : 0.0;
    for (; !(top >> 126); shift++) top <<= 1;
    double q = ldexp((double)(top / low | (top % low != 0)), -shift);
    return (a < 0) != (b < 0) ? -q : q;
}

static double tt_dt_truediv_timedelta_timedelta(tt_N_timedelta a, tt_N_timedelta b, int line) {
    if (tt_dt_td_us(b) == 0) {
        tt_dt_zero_div(line);
        return 0.0;
    }
    return tt_dt_quotient(tt_dt_td_us(a), tt_dt_td_us(b));
}

static tt_N_timedelta tt_dt_floordiv_timedelta_int(tt_N_timedelta a, int64_t n, int line) {
    if (n == 0) {
        tt_dt_zero_mod(line);
        return a;
    }
    return tt_dt_td_wide(tt_dt_wdiv(tt_dt_td_us(a), n), line);
}

static int64_t tt_dt_floordiv_timedelta_timedelta(tt_N_timedelta a, tt_N_timedelta b, int line) {
    if (tt_dt_td_us(b) == 0) {
        tt_dt_zero_mod(line);
        return 0;
    }
    tt_dt_wide q = tt_dt_wdiv(tt_dt_td_us(a), tt_dt_td_us(b));
    if (q < INT64_MIN || q > INT64_MAX) {
        tt_too_big(line);
        return 0;
    }
    return (int64_t)q;
}

static tt_N_timedelta tt_dt_mod_timedelta_timedelta(tt_N_timedelta a, tt_N_timedelta b, int line) {
    if (tt_dt_td_us(b) == 0) {
        tt_dt_zero_mod(line);
        return a;
    }
    return tt_dt_td_wide(tt_dt_wmod(tt_dt_td_us(a), tt_dt_td_us(b)), line);
}

static double tt_dt_timedelta_total_seconds(tt_N_timedelta a, int line) { return tt_dt_quotient(tt_dt_td_us(a), TT_DT_US_SEC); }

static int64_t tt_dt_now_us(void) {
    struct timespec ts;
    clock_gettime(CLOCK_REALTIME, &ts);
    return (int64_t)ts.tv_sec * TT_DT_US_SEC + (int64_t)ts.tv_nsec / 1000;
}

static bool tt_dt_tm(int64_t secs, bool local, struct tm *v, int line) {
    time_t t = (time_t)secs;
    if (tt_unwinding) return false;
    errno = 0;
    if (!(local ? localtime_r(&t, v) : gmtime_r(&t, v))) {
        tt_raise_os(errno ? errno : EINVAL, NULL, line);
        return false;
    }
    return tt_dt_date_ok((int64_t)v->tm_year + 1900, v->tm_mon + 1, v->tm_mday, line);
}

static int64_t tt_dt_local_tm(int64_t secs, struct tm *v, int line) {
    if (!tt_dt_tm(secs, true, v, line)) return 0;
    int64_t days = tt_dt_ymd2ord(v->tm_year + 1900, v->tm_mon + 1, v->tm_mday) - TT_DT_EPOCH_ORD;
    return days * 86400 + v->tm_hour * 3600 + v->tm_min * 60 + v->tm_sec - secs;
}

static int64_t tt_dt_local_off(int64_t secs, int line) {
    struct tm v;
    return tt_dt_local_tm(secs, &v, line);
}

static int64_t tt_dt_mktime(int64_t wall, int64_t fold, int line) {
    int64_t first = tt_dt_local_off(wall, line), at = wall - first, second = tt_dt_local_off(at, line);
    bool found = second == first;
    if (found) second = tt_dt_local_off(at + (fold ? TT_DT_FOLD_PROBE : -TT_DT_FOLD_PROBE), line);
    int64_t other = wall - second;
    if (tt_dt_local_off(other, line) == second) return other;
    if (found) return at;
    return (at < other) == (fold != 0) ? at : other;
}

static int64_t tt_dt_utc_us(const tt_N_datetime *a, int line) {
    if (a->f8) return tt_dt_utc_key(a) - TT_DT_EPOCH_US;
    int64_t wall = tt_dt_wall_secs(a), at = tt_dt_mktime(wall, a->f7, line);
    int64_t other = TT_PYTHON >= 312 ? tt_dt_mktime(wall, !a->f7, line) : at;
    if (other != at && (other > at) == a->f7) at = other;
    return tt_dt_local_key(a) - TT_DT_EPOCH_US - tt_dt_local_off(at, line) * TT_DT_US_SEC;
}

static tt_N_datetime tt_dt_in_zone(int64_t utc, int64_t zone, int line) {
    tt_N_datetime r = tt_dt_from_epoch_us(utc, 1, 0, line);
    int64_t fold = 0;
    if (tt_unwinding) return r;
    int64_t secs = tt_dt_wall_secs(&r);
    const tt_zi_tti *tti = tt_zi_from_utc(zone, secs, r.f0, &fold);
    r = tt_dt_shift_datetime(r, (tt_dt_wide)tti->utcoff * TT_DT_US_SEC, line);
    r.f7 = fold;
    r.f10 = zone;
    return tt_dt_settled(r);
}

static tt_N_datetime tt_dt_in_local(int64_t utc, int line) {
    int64_t secs = tt_floordiv(utc, TT_DT_US_SEC), off = tt_dt_local_off(secs, line);
    int64_t moved = off - tt_dt_local_off(secs - TT_DT_FOLD_PROBE, line);
    bool again = moved < 0 && tt_dt_local_off(secs + moved, line) == off - moved;
    if (tt_unwinding) return tt_dt_nodatetime();
    tt_N_datetime r = tt_dt_from_epoch_us(utc + off * TT_DT_US_SEC, 0, 0, line);
    r.f7 = again;
    return r;
}

static tt_N_datetime tt_dt_at_utc(int64_t utc, int64_t mode, int64_t value, int line) {
    if (mode == 2) return tt_dt_in_zone(utc, value, line);
    if (mode == 1) return tt_dt_from_epoch_us(utc + value, 1, value, line);
    return tt_dt_in_local(utc, line);
}

static tt_N_datetime tt_dt_datetime_now(int64_t mode, int64_t value, int line) { return tt_dt_at_utc(tt_dt_now_us(), mode, value, line); }

static tt_N_datetime tt_dt_datetime_utcnow(int line) { return tt_dt_from_epoch_us(tt_dt_now_us(), 0, 0, line); }

static tt_N_datetime tt_dt_datetime_today(int line) { return tt_dt_datetime_now(0, 0, line); }

static tt_N_date tt_dt_date_today(int line) {
    tt_N_datetime now = tt_dt_datetime_now(0, 0, line);
    return (tt_N_date){now.f0, now.f1, now.f2};
}

static bool tt_dt_stamp_ok(double whole, bool local, struct tm *v, int line) {
    if (isnan(whole)) tt_raise(TT_VALUE_ERROR, "Invalid value NaN (not a number)", line);
    else if (!(whole >= -0x1p63 && whole < 0x1p63)) tt_raise(TT_OVERFLOW_ERROR, "timestamp out of range for platform time_t", line);
    else return tt_dt_tm((int64_t)whole, local, v, line);
    return false;
}

static bool tt_dt_stamp_us(double ts, bool local, int64_t *utc, int line) {
    struct tm v;
    double whole, us = rint(modf(ts, &whole) * 1e6);
    if (us >= 1e6) {
        whole += 1;
        us -= 1e6;
    } else if (us < 0) {
        whole -= 1;
        us += 1e6;
    }
    if (!tt_dt_stamp_ok(whole, local, &v, line)) return false;
    *utc = (int64_t)whole * TT_DT_US_SEC + (int64_t)us;
    return true;
}

static tt_N_datetime tt_dt_datetime_fromtimestamp(double ts, int64_t mode, int64_t value, int line) {
    int64_t utc;
    return tt_dt_stamp_us(ts, mode == 0, &utc, line) ? tt_dt_at_utc(utc, mode, value, line) : tt_dt_nodatetime();
}

static tt_N_datetime tt_dt_datetime_utcfromtimestamp(double ts, int line) {
    int64_t utc;
    return tt_dt_stamp_us(ts, false, &utc, line) ? tt_dt_from_epoch_us(utc, 0, 0, line) : tt_dt_nodatetime();
}

static tt_N_date tt_dt_date_fromtimestamp(double ts, int line) {
    struct tm v;
    if (!tt_dt_stamp_ok(floor(ts), true, &v, line)) return (tt_N_date){1, 1, 1};
    return (tt_N_date){v.tm_year + 1900, v.tm_mon + 1, v.tm_mday};
}

static double tt_dt_datetime_timestamp(tt_N_datetime a, int line) {
    if (a.f8) return tt_dt_quotient(tt_dt_utc_us(&a, line), TT_DT_US_SEC);
    int64_t wall = tt_dt_wall_secs(&a);
    return (double)tt_dt_mktime(wall, a.f7, line) + (double)a.f6 / 1e6;
}

static int64_t tt_dt_local_zone(int64_t utc, int line) {
    struct tm v = {0};
    char name[TT_ZI_ABBR];
    int64_t secs = tt_floordiv(utc, TT_DT_US_SEC), off = tt_dt_local_tm(secs, &v, line);
    if (tt_unwinding) return 0;
    if (strftime(name, sizeof name, "%Z", &v) == 0) name[0] = '\0';
    return tt_decodes(name, (int64_t)strlen(name), line) ? tt_zi_fixed(off, name) : 0;
}

static tt_N_datetime tt_dt_datetime_astimezone(tt_N_datetime a, int64_t mode, int64_t value, int line) {
    if (mode == 2 && a.f10 == value) return a;
    int64_t utc = tt_dt_utc_us(&a, line);
    bool same = mode == 1 && a.f8 && !a.f10 && a.f9 == value;
    if (!same) tt_dt_from_epoch_us(utc, 1, 0, line);
    if (tt_unwinding) return a;
    if (mode != 0) return tt_dt_at_utc(utc, mode, value, line);
    int64_t local = tt_dt_local_zone(utc, line);
    return tt_unwinding ? a : tt_dt_in_zone(utc, local, line);
}

static int64_t tt_dt_datetime_tzkind(tt_N_datetime a, int line) { return a.f10 ? 2 : a.f8; }
static int64_t tt_dt_datetime_tzkept(tt_N_datetime a, int line) { return 1 + tt_dt_datetime_tzkind(a, line); }
static int64_t tt_dt_datetime_tzvalue(tt_N_datetime a, int line) { return a.f10 ? a.f10 : a.f9; }
static int64_t tt_dt_time_tzkind(tt_N_time a, int line) { return a.f5; }
static int64_t tt_dt_time_tzkept(tt_N_time a, int line) { return 1 + a.f5; }
static int64_t tt_dt_time_tzvalue(tt_N_time a, int line) { return a.f6; }

static tt_N_datetime tt_dt_datetime_combine(tt_N_date d, tt_N_time t, int64_t mode, int64_t value, int line) {
    int64_t into = mode == 0 ? t.f5 : mode - 1, at = mode == 0 ? t.f6 : value;
    return tt_dt_datetime(d.f0, d.f1, d.f2, t.f0, t.f1, t.f2, t.f3, into, at, t.f4, line);
}

static tt_N_date tt_dt_datetime_date(tt_N_datetime a, int line) { return (tt_N_date){a.f0, a.f1, a.f2}; }
static tt_N_time tt_dt_datetime_time(tt_N_datetime a, int line) { return (tt_N_time){a.f3, a.f4, a.f5, a.f6, a.f7, 0, 0}; }

#define TT_DT_PICK(v, old) ((v) == TT_DT_KEEP ? (old) : (v))

static tt_N_date tt_dt_date_replace(tt_N_date d, int64_t y, int64_t m, int64_t dd, int line) {
    return tt_dt_date(TT_DT_PICK(y, d.f0), TT_DT_PICK(m, d.f1), TT_DT_PICK(dd, d.f2), line);
}

static tt_N_datetime tt_dt_datetime_replace(tt_N_datetime a, int64_t y, int64_t m, int64_t d, int64_t h, int64_t mi, int64_t s, int64_t us, int64_t mode, int64_t off, int64_t fold, int line) {
    int64_t kept = a.f10 ? 2 : a.f8, value = a.f10 ? a.f10 : a.f9;
    int64_t into = mode == 0 ? kept : mode - 1, at = mode == 0 ? value : mode == 1 ? 0 : off;
    return tt_dt_datetime(TT_DT_PICK(y, a.f0), TT_DT_PICK(m, a.f1), TT_DT_PICK(d, a.f2), TT_DT_PICK(h, a.f3), TT_DT_PICK(mi, a.f4), TT_DT_PICK(s, a.f5), TT_DT_PICK(us, a.f6), into, at, TT_DT_PICK(fold, a.f7), line);
}

static tt_N_time tt_dt_time_replace(tt_N_time a, int64_t h, int64_t mi, int64_t s, int64_t us, int64_t mode, int64_t off, int64_t fold, int line) {
    int64_t aware = mode == 0 ? a.f5 : mode == 2, offset = mode == 0 ? a.f6 : mode == 2 ? off : 0;
    return tt_dt_time(TT_DT_PICK(h, a.f0), TT_DT_PICK(mi, a.f1), TT_DT_PICK(s, a.f2), TT_DT_PICK(us, a.f3), aware, offset, TT_DT_PICK(fold, a.f4), line);
}

static bool tt_truth_N_timedelta(tt_N_timedelta t) { return t.f0 || t.f1 || t.f2; }

static tt_N_ZoneInfo tt_dt_ZoneInfo(tt_str *key, int line) { return (tt_N_ZoneInfo){tt_zi_open(key, line)}; }

static tt_str tt_dt_zoneinfo_key(tt_N_ZoneInfo z, int line) {
    tt_str key = tt_zi_key_view(z.f0);
    return tt_str_new(key.ptr, key.len);
}
