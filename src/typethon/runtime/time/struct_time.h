#if defined(__linux__) && !defined(__USE_MISC)
#define TT_TM_OFFSET __tm_gmtoff
#define TT_TM_ZONE __tm_zone
#else
#define TT_TM_OFFSET tm_gmtoff
#define TT_TM_ZONE tm_zone
#endif

static struct tm tt_tm_now;
static char tt_tm_name[64];

static void tt_tm_break(int64_t secs, bool local, int line) {
    time_t at = (time_t)secs;
    errno = 0;
    struct tm *made = local ? localtime_r(&at, &tt_tm_now) : gmtime_r(&at, &tt_tm_now);
    if (!made) tt_raise_os(errno ? errno : EINVAL, NULL, line);
}

static int64_t tt_tm_part(int64_t i, int line) {
    const struct tm *t = &tt_tm_now;
    const int64_t parts[] = {(int64_t)t->tm_year + 1900, t->tm_mon + 1, t->tm_mday, t->tm_hour, t->tm_min, t->tm_sec,
                             (t->tm_wday + 6) % 7, t->tm_yday + 1, t->tm_isdst, t->TT_TM_OFFSET};
    return parts[i];
}

static tt_str tt_tm_zone(int line) {
    const char *zone = tt_tm_now.TT_TM_ZONE;
    return zone ? tt_str_new(zone, (int64_t)strlen(zone)) : tt_no_str();
}

static void tt_tm_put(int64_t i, int64_t v, int line) {
    struct tm *t = &tt_tm_now;
    int *const fields[] = {&t->tm_year, &t->tm_mon,  &t->tm_mday, &t->tm_hour, &t->tm_min,
                           &t->tm_sec,  &t->tm_wday, &t->tm_yday, &t->tm_isdst};
    if (i == 0) memset(t, 0, sizeof *t);
    *fields[i] = (int)(i == 0 ? v - 1900 : v);
}

static void tt_tm_put_zone(tt_str *zone, int64_t offset, bool known, int line) {
    snprintf(tt_tm_name, sizeof tt_tm_name, "%.*s", (int)zone->len, zone->ptr);
    tt_tm_now.TT_TM_ZONE = known ? tt_tm_name : NULL;
    tt_tm_now.TT_TM_OFFSET = (long)offset;
}

static double tt_tm_make(int line) {
    struct tm given = tt_tm_now;
    given.tm_wday = -1;
    time_t made = mktime(&given);
    if (made == (time_t)-1 && given.tm_wday == -1) tt_raise(TT_OVERFLOW_ERROR, "mktime argument out of range", line);
    return (double)made;
}

static tt_str tt_tm_format(tt_str *format, int line) { return tt_time_format(format, &tt_tm_now, line); }
