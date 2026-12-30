#include <sys/stat.h>

#define TT_ZI_ABBR 32
#define TT_ZI_DAY 86400
#define TT_ZI_LIMIT (INT64_C(1) << 24)
#define TT_ZI_DEFAULT "/usr/share/zoneinfo:/usr/lib/zoneinfo:/usr/share/lib/zoneinfo:/etc/zoneinfo"

typedef struct {
    int64_t utcoff, dstoff;
    char abbr[TT_ZI_ABBR];
} tt_zi_tti;

typedef struct {
    int kind;
    int64_t month, week, day, secs;
} tt_zi_day;

typedef struct {
    bool fixed;
    int64_t diff;
    tt_zi_tti std, dst;
    tt_zi_day start, end;
} tt_zi_rule;

typedef struct {
    char *key;
    int64_t key_len, count, kinds, before;
    int64_t *times, *utc, *wall[2], *index;
    tt_zi_tti *ttis;
    tt_zi_rule after;
} tt_zone;

typedef struct {
    const unsigned char *data;
    int64_t len, at;
    bool bad;
} tt_zi_in;

typedef struct {
    int version;
    int64_t isut, isstd, leap, times, types, chars;
} tt_zi_head;

typedef struct {
    tt_zi_head head;
    const unsigned char *times, *index, *types, *chars;
    int width;
} tt_zi_raw;

static const tt_zi_tti tt_zi_none = {0, 0, {0}};
static tt_zone **tt_zi_zones;
static int64_t tt_zi_count;
static int64_t tt_zi_cap;
static const char *tt_zi_path;
static void tt_path_repr(tt_text *t, tt_str *path);
static void tt_raise_os(int e, tt_str *path, int line);

static void tt_zi_invalid(const char *what, int line) {
    char msg[96];
    snprintf(msg, sizeof msg, "Invalid TZif file: %s", what);
    tt_raise(TT_VALUE_ERROR, msg, line);
}

static const unsigned char *tt_zi_take(tt_zi_in *in, int64_t n) {
    if (n < 0 || n > in->len - in->at) {
        in->bad = true;
        return NULL;
    }
    in->at += n;
    return in->data + in->at - n;
}

static int64_t tt_zi_be(const unsigned char *p, int width) {
    uint64_t v = 0, sign = (uint64_t)1 << (width * 8 - 1);
    for (int i = 0; i < width; i++) v = (v << 8) | p[i];
    return (int64_t)((v ^ sign) - sign);
}

static bool tt_zi_header(tt_zi_in *in, tt_zi_head *h, int line) {
    if (in->len - in->at < 4 || memcmp(in->data + in->at, "TZif", 4) != 0) {
        tt_raise(TT_VALUE_ERROR, "Invalid TZif file: magic not found", line);
        return false;
    }
    const unsigned char *p = tt_zi_take(in, 44);
    int64_t *fields[6] = {&h->isut, &h->isstd, &h->leap, &h->times, &h->types, &h->chars};
    if (!p) {
        tt_zi_invalid("the header is cut short", line);
        return false;
    }
    h->version = p[4] == 0 ? 1 : p[4] >= '1' && p[4] <= '9' ? p[4] - '0' : 0;
    bool sane = h->version > 0;
    for (int i = 0; i < 6; i++) {
        *fields[i] = tt_zi_be(p + 20 + 4 * i, 4);
        sane = sane && *fields[i] >= 0;
    }
    if (!sane) tt_zi_invalid("the header holds a bad count", line);
    return sane;
}

static bool tt_zi_section(tt_zi_in *in, tt_zi_raw *r, int line) {
    r->width = r->head.version == 1 ? 4 : 8;
    r->times = tt_zi_take(in, r->head.times * r->width);
    r->index = tt_zi_take(in, r->head.times);
    r->types = tt_zi_take(in, r->head.types * 6);
    r->chars = tt_zi_take(in, r->head.chars);
    if (in->bad) tt_zi_invalid("the data is cut short", line);
    return !in->bad;
}

static bool tt_zi_digit(const char *s, int64_t n, int64_t at) { return at < n && s[at] >= '0' && s[at] <= '9'; }

static int64_t tt_zi_abbr_end(const char *s, int64_t n, int64_t at) {
    int64_t i = at;
    if (i < n && s[i] == '<') {
        for (i++; i < n && (tt_isalnum((unsigned char)s[i]) || s[i] == '+' || s[i] == '-'); i++) {}
        return i < n && s[i] == '>' && i > at + 1 ? i + 1 : -1;
    }
    while (i < n && s[i] != '\0' && !strchr("<0123456789:.+-", s[i])) i++;
    return i > at ? i : -1;
}

static int64_t tt_zi_clock_end(const char *s, int64_t n, int64_t at) {
    int64_t i = at;
    int digits = 0;
    if (i < n && (s[i] == '+' || s[i] == '-')) i++;
    for (; digits < 3 && tt_zi_digit(s, n, i); digits++) i++;
    if (digits == 0) return at;
    for (int part = 0; part < 2 && i < n && s[i] == ':' && tt_zi_digit(s, n, i + 1) && tt_zi_digit(s, n, i + 2); part++) i += 3;
    return i;
}

static bool tt_zi_clock(const char *s, int64_t at, int64_t end, int64_t limit, int64_t *total, bool *negative) {
    if (at >= end || tt_zi_clock_end(s, end, at) != end) return false;
    int64_t i = at + (s[at] == '+' || s[at] == '-'), parts[3] = {0, 0, 0};
    *negative = s[at] == '-';
    for (int k = 0; k < 3 && i < end; k++) {
        for (; i < end && s[i] >= '0' && s[i] <= '9'; i++) parts[k] = parts[k] * 10 + (s[i] - '0');
        i += i < end && s[i] == ':';
    }
    *total = parts[0] * 3600 + parts[1] * 60 + parts[2];
    return parts[0] <= limit;
}

static bool tt_zi_delta(const char *s, int64_t at, int64_t end, int64_t *out) {
    int64_t total = 0;
    bool negative = false;
    if (!tt_zi_clock(s, at, end, 24, &total, &negative)) return false;
    *out = negative ? total : -total;
    return true;
}

static bool tt_zi_name(tt_zi_tti *t, const char *s, int64_t at, int64_t end) {
    while (at < end && (s[at] == '<' || s[at] == '>')) at++;
    while (end > at && (s[end - 1] == '<' || s[end - 1] == '>')) end--;
    if (end - at >= TT_ZI_ABBR) return false;
    memcpy(t->abbr, s + at, (size_t)(end - at));
    t->abbr[end - at] = '\0';
    return true;
}

static bool tt_zi_month_rule(const char *s, int64_t at, int64_t end, tt_zi_day *d) {
    int64_t i = at + 1, month = 0;
    int digits = 0;
    for (; digits < 2 && tt_zi_digit(s, end, i); digits++) month = month * 10 + (s[i++] - '0');
    if (digits == 0 || i >= end || s[i] != '.' || end - i != 4 || !tt_zi_digit(s, end, i + 1) || !tt_zi_digit(s, end, i + 3)) return false;
    d->kind = 0;
    d->month = month;
    d->week = s[i + 1] - '0';
    d->day = s[i + 3] - '0';
    return month >= 1 && month <= 12 && d->week >= 1 && d->week <= 5 && d->day <= 6;
}

static bool tt_zi_year_rule(const char *s, int64_t at, int64_t end, tt_zi_day *d) {
    int64_t i = at + (at < end && s[at] == 'J'), value = 0;
    int digits = 0;
    d->kind = i > at ? 1 : 2;
    i += i < end && s[i] == '+';
    for (; digits < 9 && tt_zi_digit(s, end, i); digits++) value = value * 10 + (s[i++] - '0');
    d->day = value;
    return digits > 0 && i == end && value >= (d->kind == 1) && value <= 365;
}

static bool tt_zi_parse_day(const char *s, int64_t at, int64_t end, tt_zi_day *d) {
    int64_t slash = at, total = 0;
    bool negative = false;
    while (slash < end && s[slash] != '/') slash++;
    d->secs = 7200;
    if (slash < end) {
        if (!tt_zi_clock(s, slash + 1, end, 167, &total, &negative)) return false;
        d->secs = negative ? -total : total;
    }
    return at < slash && s[at] == 'M' ? tt_zi_month_rule(s, at, slash, d) : tt_zi_year_rule(s, at, slash, d);
}

static bool tt_zi_parse_rules(const char *s, int64_t from, int64_t n, tt_zi_rule *r) {
    int64_t second = from;
    while (second < n && s[second] != ',') second++;
    r->fixed = false;
    return second < n && tt_zi_parse_day(s, from, second, &r->start) && tt_zi_parse_day(s, second + 1, n, &r->end);
}

static bool tt_zi_parse_offsets(const char *s, int64_t comma, int64_t *at, int64_t *std, int64_t *dst, bool *has_dst, tt_zi_rule *r) {
    int64_t stop = tt_zi_clock_end(s, comma, *at);
    *has_dst = false;
    if (*at >= comma) return true;
    if (stop == *at || !tt_zi_delta(s, *at, stop, std)) return false;
    *at = stop;
    if (*at >= comma) return true;
    *has_dst = true;
    stop = tt_zi_abbr_end(s, comma, *at);
    if (stop < 0 || !tt_zi_name(&r->dst, s, *at, stop)) return false;
    *at = stop;
    *dst = *std + 3600;
    if (*at < comma) {
        stop = tt_zi_clock_end(s, comma, *at);
        if (stop != comma || !tt_zi_delta(s, *at, stop, dst)) return false;
    }
    return true;
}

static bool tt_zi_parse_tz(const char *s, int64_t n, tt_zi_rule *r) {
    int64_t comma = 0, at = 0, std = 0, dst = 0, end;
    bool has_dst = false;
    while (comma < n && s[comma] != ',') comma++;
    end = tt_zi_abbr_end(s, comma, 0);
    memset(r, 0, sizeof(tt_zi_rule));
    r->fixed = true;
    if (end < 0 || !tt_zi_name(&r->std, s, 0, end)) return false;
    at = end;
    if (!tt_zi_parse_offsets(s, comma, &at, &std, &dst, &has_dst, r)) return false;
    r->std.utcoff = std;
    if (!has_dst) return comma == n;
    r->dst.utcoff = dst;
    r->dst.dstoff = r->diff = dst - std;
    return comma < n && tt_zi_parse_rules(s, comma + 1, n, r);
}

static void tt_zi_free(tt_zone *z) {
    tt_free(z->key);
    tt_free(z->times);
    tt_free(z->index);
    tt_free(z->ttis);
    tt_free(z);
}

static void tt_zi_release(void) {
    for (int64_t i = 0; i < tt_zi_count; i++) tt_zi_free(tt_zi_zones[i]);
    tt_free(tt_zi_zones);
    tt_zi_zones = NULL;
    tt_zi_count = tt_zi_cap = 0;
}

static bool tt_zi_dst_flag(const tt_zi_raw *r, int64_t type) { return r->types[type * 6 + 4] != 0; }

static void tt_zi_infer(tt_zone *z, const tt_zi_raw *r) {
    int64_t wanted = 0, found = 0;
    bool finished = false;
    for (int64_t t = 0; t < z->kinds; t++) wanted += tt_zi_dst_flag(r, t);
    for (int64_t i = 1; i < z->count && !finished; i++) {
        int64_t idx = z->index[i], diff = 0;
        finished = wanted == found;
        if (finished || !tt_zi_dst_flag(r, idx) || z->ttis[idx].dstoff != 0) continue;
        if (!tt_zi_dst_flag(r, z->index[i - 1])) diff = z->ttis[idx].utcoff - z->ttis[z->index[i - 1]].utcoff;
        if (!diff && idx < z->kinds - 1 && i + 1 < z->count) {
            if (tt_zi_dst_flag(r, z->index[i + 1])) continue;
            diff = z->ttis[idx].utcoff - z->ttis[z->index[i + 1]].utcoff;
        }
        found += diff != 0;
        z->ttis[idx].dstoff = diff;
    }
    for (int64_t t = 0; t < z->kinds && !finished; t++)
        if (z->ttis[t].dstoff == 0 && tt_zi_dst_flag(r, t)) z->ttis[t].dstoff = 3600;
}

static void tt_zi_walls(tt_zone *z, const tt_zi_raw *r) {
    for (int64_t i = 0, n = z->count; i < n; i++) {
        int64_t now = z->ttis[z->index[i]].utcoff, was = i ? z->ttis[z->index[i - 1]].utcoff : z->kinds > 1 ? z->ttis[0].utcoff : now;
        z->wall[0][i] = z->utc[i] + (was > now ? was : now);
        z->wall[1][i] = z->utc[i] + (was > now ? now : was);
    }
    z->before = -1;
    for (int64_t t = 0; t < z->kinds && z->before < 0; t++)
        if (!tt_zi_dst_flag(r, t)) z->before = t;
    if (z->before < 0 && z->count > 0) z->before = z->index[0];
}

static bool tt_zi_types(tt_zone *z, const tt_zi_raw *r, int line) {
    for (int64_t t = 0; t < z->kinds; t++) {
        const unsigned char *rec = r->types + t * 6, *start, *stop;
        tt_zi_tti *tti = &z->ttis[t];
        tti->utcoff = tt_zi_be(rec, 4);
        if (tti->utcoff <= -TT_ZI_DAY || tti->utcoff >= TT_ZI_DAY || rec[5] >= r->head.chars) {
            tt_zi_invalid("a local time type is out of range", line);
            return false;
        }
        start = r->chars + rec[5];
        stop = memchr(start, 0, (size_t)(r->head.chars - rec[5]));
        if (!stop || stop - start >= TT_ZI_ABBR) {
            tt_zi_invalid("a time zone abbreviation is not usable", line);
            return false;
        }
        if (!tt_decodes((const char *)start, stop - start, line)) return false;
        memcpy(tti->abbr, start, (size_t)(stop - start));
    }
    return true;
}

static bool tt_zi_transitions(tt_zone *z, const tt_zi_raw *r, int line) {
    for (int64_t i = 0; i < z->count; i++) {
        z->utc[i] = tt_zi_be(r->times + i * r->width, r->width);
        z->index[i] = r->index[i];
        if (z->index[i] >= z->kinds) {
            tt_zi_invalid("a transition names a missing local time type", line);
            return false;
        }
    }
    return true;
}

static bool tt_zi_after(tt_zone *z, const char *footer, int64_t size, int line) {
    if (!tt_decodes(footer, size, line)) return false;
    if (size > 0 && tt_zi_parse_tz(footer, size, &z->after)) return true;
    if (size > 0) {
        char msg[96];
        snprintf(msg, sizeof msg, "Invalid TZ string: %.*s", (int)(size > 60 ? 60 : size), footer);
        tt_raise(TT_VALUE_ERROR, msg, line);
        return false;
    }
    if (z->kinds == 0) {
        tt_raise(TT_VALUE_ERROR, "No time zone information found.", line);
        return false;
    }
    memset(&z->after, 0, sizeof(tt_zi_rule));
    z->after.fixed = true;
    z->after.std = z->ttis[z->count ? z->index[z->count - 1] : z->kinds - 1];
    return true;
}

static bool tt_zi_blocks(tt_zi_in *in, tt_zi_raw *r, const char **footer, int64_t *size, int line) {
    tt_zi_head first;
    if (!tt_zi_header(in, &r->head, line)) return false;
    first = r->head;
    if (first.version > 1) {
        tt_zi_take(in, first.times * 5 + first.types * 6 + first.chars + first.leap * 8 + first.isstd + first.isut);
        if (in->bad || !tt_zi_header(in, &r->head, line)) return false;
    }
    if (!tt_zi_section(in, r, line)) return false;
    *size = 0;
    if (r->head.version > 1) {
        const unsigned char *newline;
        tt_zi_take(in, r->head.isut + r->head.isstd + r->head.leap * 12);
        newline = in->bad ? NULL : tt_zi_take(in, 1);
        *footer = (const char *)in->data + in->at;
        const unsigned char *stop = newline && *newline == '\n' ? memchr(in->data + in->at, '\n', (size_t)(in->len - in->at)) : NULL;
        if (!stop) {
            tt_zi_invalid("the footer is missing", line);
            return false;
        }
        *size = (const char *)stop - *footer;
    }
    return true;
}

static tt_zone *tt_zi_load(const unsigned char *data, int64_t len, int line) {
    tt_zi_in in = {data, len, 0, false};
    tt_zi_raw raw;
    const char *footer = "";
    int64_t size = 0;
    memset(&raw, 0, sizeof raw);
    if (!tt_zi_blocks(&in, &raw, &footer, &size, line)) return NULL;
    tt_zone *z = tt_alloc(sizeof(tt_zone));
    memset(z, 0, sizeof(tt_zone));
    z->count = raw.head.times;
    z->kinds = raw.head.types;
    z->times = tt_alloc((size_t)tt_size(0, tt_size(0, z->count, 3), (int64_t)sizeof(int64_t)));
    z->index = tt_alloc((size_t)tt_size(0, z->count, (int64_t)sizeof(int64_t)));
    z->ttis = tt_alloc((size_t)tt_size(0, z->kinds, (int64_t)sizeof(tt_zi_tti)));
    memset(z->ttis, 0, (size_t)z->kinds * sizeof(tt_zi_tti));
    z->utc = z->times;
    z->wall[0] = z->times + z->count;
    z->wall[1] = z->times + z->count * 2;
    if (tt_zi_types(z, &raw, line) && tt_zi_transitions(z, &raw, line)) {
        tt_zi_infer(z, &raw);
        tt_zi_walls(z, &raw);
        if (tt_zi_after(z, footer, size, line)) return z;
    }
    tt_zi_free(z);
    return NULL;
}

static int64_t tt_zi_leap(int64_t y) { return y % 4 == 0 && (y % 100 != 0 || y % 400 == 0); }

static int64_t tt_zi_jan1(int64_t year) {
    int64_t y = year - 1;
    return y * 365 + y / 4 - y / 100 + y / 400 - 719162;
}

static int64_t tt_zi_day_at(const tt_zi_day *d, int64_t year) {
    static const int64_t before[13] = {0, 0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334};
    static const int64_t length[13] = {0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
    int64_t jan1 = tt_zi_jan1(year), leap = tt_zi_leap(year), day = jan1 + d->day;
    if (d->kind == 1) day = jan1 + d->day - 1 + (leap && d->day >= 60);
    if (d->kind == 0) {
        int64_t m = d->month, first = jan1 + before[m] + (m > 2 && leap), size = length[m] + (m == 2 && leap);
        int64_t at = (d->day - (first % 7 + 11) % 7 + 7) % 7 + 1 + (d->week - 1) * 7;
        day = first + (at > size ? at - 7 : at) - 1;
    }
    return day * TT_ZI_DAY + d->secs;
}

static const tt_zi_tti *tt_zi_pick(const tt_zi_rule *r, int64_t start, int64_t end, int64_t ts) {
    bool dst = start < end ? start <= ts && ts < end : !(end <= ts && ts < start);
    return dst ? &r->dst : &r->std;
}

static int64_t tt_zi_bisect(const int64_t *a, int64_t n, int64_t x) {
    int64_t lo = 0, hi = n;
    while (lo < hi) {
        int64_t mid = lo + (hi - lo) / 2;
        if (x < a[mid]) hi = mid;
        else lo = mid + 1;
    }
    return lo;
}

static const tt_zone *tt_zi_zone(int64_t id) { return id >= 1 && id <= tt_zi_count ? tt_zi_zones[id - 1] : NULL; }

static const tt_zi_tti *tt_zi_wall_rule(const tt_zi_rule *r, int64_t ts, int64_t year, int64_t fold) {
    if (r->fixed) return &r->std;
    int64_t start = tt_zi_day_at(&r->start, year), end = tt_zi_day_at(&r->end, year);
    if (fold == (r->diff >= 0)) end -= r->diff;
    else start += r->diff;
    return tt_zi_pick(r, start, end, ts);
}

static const tt_zi_tti *tt_zi_lookup(int64_t id, int64_t ts, int64_t year, int64_t fold) {
    const tt_zone *z = tt_zi_zone(id);
    if (!z) return &tt_zi_none;
    const int64_t *lt = z->wall[fold != 0];
    if (z->count && ts < lt[0]) return &z->ttis[z->before];
    if (!z->count || ts > lt[z->count - 1]) return tt_zi_wall_rule(&z->after, ts, year, fold != 0);
    return &z->ttis[z->index[tt_zi_bisect(lt, z->count, ts) - 1]];
}

static const tt_zi_tti *tt_zi_utc_rule(const tt_zi_rule *r, int64_t ts, int64_t year, int64_t *fold) {
    int64_t start = tt_zi_day_at(&r->start, year) - r->std.utcoff, end = tt_zi_day_at(&r->end, year) - r->dst.utcoff;
    int64_t from = r->diff > 0 ? end : start, to = r->diff > 0 ? end + r->diff : start - r->diff;
    *fold = from <= ts && ts < to;
    return tt_zi_pick(r, start, end, ts);
}

static const tt_zi_tti *tt_zi_from_utc(int64_t id, int64_t ts, int64_t year, int64_t *fold) {
    const tt_zone *z = tt_zi_zone(id);
    int64_t n = z ? z->count : 0, idx;
    const tt_zi_tti *before, *now;
    *fold = 0;
    if (!z) return &tt_zi_none;
    if (n >= 1 && ts < z->utc[0]) return &z->ttis[z->before];
    if ((n == 0 || ts > z->utc[n - 1]) && !z->after.fixed) return tt_zi_utc_rule(&z->after, ts, year, fold);
    if (n == 0) return &z->after.std;
    idx = tt_zi_bisect(z->utc, n, ts);
    before = &z->ttis[z->before];
    now = &z->ttis[z->index[0]];
    if (n > 1 && ts >= z->utc[1] && idx >= 2) {
        before = &z->ttis[z->index[idx - 2]];
        now = &z->ttis[z->index[idx - 1]];
    } else if (ts > z->utc[n - 1]) {
        before = &z->ttis[z->index[n - 1]];
        now = &z->after.std;
    }
    *fold = before->utcoff - now->utcoff > ts - z->utc[idx > 0 ? idx - 1 : 0];
    return now;
}

static tt_str tt_zi_key_view(int64_t id) {
    const tt_zone *z = tt_zi_zone(id);
    return z ? tt_str_view(z->key, z->key_len) : tt_no_str();
}

static void tt_zi_repr_text(tt_text *t, int64_t id) {
    tt_str key = tt_zi_key_view(id);
    tt_text_put(t, "zoneinfo.ZoneInfo(key=", 22);
    tt_path_repr(t, &key);
    tt_text_put(t, ")", 1);
}

static int tt_zi_repr(char *b, size_t n, int64_t id) {
    tt_text t = {0};
    size_t k;
    tt_zi_repr_text(&t, id);
    k = t.len < n ? t.len : n - 1;
    memcpy(b, t.ptr, k);
    b[k] = '\0';
    tt_free(t.ptr);
    return (int)k;
}

static bool tt_zi_normal(const char *k, int64_t n) {
    bool lead = true;
    if (n == 0) return false;
    for (int64_t i = 0, j; i <= n; i = j + 1) {
        for (j = i; j < n && k[j] != '/'; j++) {}
        bool dots = j - i == 2 && k[i] == '.' && k[i + 1] == '.';
        if (j == i || (j - i == 1 && k[i] == '.' && n > 1) || (dots && !lead)) return false;
        lead = lead && dots;
    }
    return true;
}

static bool tt_zi_escapes(const char *k, int64_t n) {
    return (n == 1 && k[0] == '.') || (n >= 2 && k[0] == '.' && k[1] == '.' && (n == 2 || k[2] == '/'));
}

static bool tt_zi_valid(tt_str *key, int line) {
    const char *rule = NULL;
    tt_text shown = {0};
    if (key->len > 0 && key->ptr[0] == '/') rule = "ZoneInfo keys may not be absolute paths, got: ";
    else if (!tt_zi_normal(key->ptr, key->len)) rule = "ZoneInfo keys must be normalized relative paths, got: ";
    else if (tt_zi_escapes(key->ptr, key->len)) rule = "ZoneInfo keys must refer to subdirectories of TZPATH, got: ";
    if (!rule) return true;
    tt_text_put(&shown, rule, strlen(rule));
    tt_text_put(&shown, key->ptr, (size_t)key->len);
    tt_raise_text(TT_VALUE_ERROR, &shown, shown.len, line);
    return false;
}

static void tt_zi_missing(tt_str *key, int line) {
    static const char head[] = "No time zone found with key ";
    tt_text raw = {0}, shown = {0};
    tt_text_put(&raw, head, sizeof head - 1);
    tt_text_put(&raw, key->ptr, (size_t)key->len);
    tt_str message = tt_str_view(raw.ptr, (int64_t)raw.len);
    tt_path_repr(&shown, &message);
    tt_raise_text(TT_ZONE_INFO_NOT_FOUND_ERROR, &shown, shown.len, line);
    tt_raised.key = TT_STR_KEY;
    tt_keep(&tt_raised.key_str, message, line);
    tt_free(raw.ptr);
}

static unsigned char *tt_zi_slurp(const char *path, int64_t size, int64_t *got, int line) {
    FILE *f = fopen(path, "rb");
    unsigned char *data;
    if (!f) {
        int err = errno;
        tt_str shown = tt_outside_cstr(path, line);
        tt_raise_os(err, &shown, line);
        tt_drop_str(&shown);
        return NULL;
    }
    data = tt_alloc((size_t)tt_size(0, size + 1, 1));
    *got = (int64_t)fread(data, 1, (size_t)size, f);
    fclose(f);
    return data;
}

static unsigned char *tt_zi_read_in(const char *dir, size_t dir_len, tt_str *key, int64_t *got, int line) {
    char *path = tt_alloc((size_t)tt_size((int64_t)dir_len + 2, key->len, 1));
    unsigned char *data = NULL;
    struct stat st;
    memcpy(path, dir, dir_len);
    path[dir_len] = '/';
    memcpy(path + dir_len + (dir_len > 0 && dir[dir_len - 1] != '/'), key->ptr, (size_t)key->len);
    path[dir_len + (dir_len > 0 && dir[dir_len - 1] != '/') + (size_t)key->len] = '\0';
    *got = -1;
    if (stat(path, &st) == 0 && S_ISREG(st.st_mode)) {
        if (st.st_size > TT_ZI_LIMIT) tt_zi_invalid("the file is too large", line);
        else data = tt_zi_slurp(path, (int64_t)st.st_size, got, line);
        *got = data ? *got : -2;
    }
    tt_free(path);
    return data;
}

static const char *tt_zi_folders(void) {
    const char *env = getenv("PYTHONTZPATH");
    return tt_zi_path ? tt_zi_path : env ? env : TT_ZI_DEFAULT;
}

static unsigned char *tt_zi_find(tt_str *key, int64_t *got, int line) {
    const char *p = tt_zi_folders();
    *got = -1;
    while (*p && !memchr(key->ptr, 0, (size_t)key->len)) {
        const char *stop = strchr(p, ':');
        size_t size = stop ? (size_t)(stop - p) : strlen(p);
        unsigned char *data = size > 0 && p[0] == '/' ? tt_zi_read_in(p, size, key, got, line) : NULL;
        if (*got != -1 || data) return data;
        p = stop ? stop + 1 : p + size;
    }
    return NULL;
}

static void tt_zi_register(tt_zone *z) {
    if (tt_zi_count == tt_zi_cap) {
        tt_zi_cap = tt_zi_cap ? tt_zi_cap * 2 : 8;
        tt_zi_zones = tt_realloc(tt_zi_zones, (size_t)tt_size(0, tt_zi_cap, (int64_t)sizeof(tt_zone *)));
    }
    tt_zi_zones[tt_zi_count++] = z;
    tt_on_exit(tt_zi_release);
}

static bool tt_zi_local(const tt_zone *z) { return z && z->key_len < 0; }

static int64_t tt_zi_fixed(int64_t utcoff, const char *name) {
    for (int64_t i = 0; i < tt_zi_count; i++) {
        const tt_zone *had = tt_zi_zones[i];
        if (tt_zi_local(had) && had->after.std.utcoff == utcoff && strcmp(had->after.std.abbr, name) == 0) return i + 1;
    }
    tt_zone *made = tt_alloc(sizeof(tt_zone));
    memset(made, 0, sizeof *made);
    made->key_len = -1;
    made->after.fixed = true;
    made->after.std.utcoff = utcoff;
    snprintf(made->after.std.abbr, TT_ZI_ABBR, "%s", name);
    tt_zi_register(made);
    return tt_zi_count;
}

static int64_t tt_zi_open(tt_str *key, int line) {
    int64_t got = -1;
    unsigned char *data;
    tt_zone *z;
    for (int64_t i = 0; i < tt_zi_count; i++)
        if (tt_zi_zones[i]->key_len == key->len && memcmp(tt_zi_zones[i]->key, key->ptr, (size_t)key->len) == 0) return i + 1;
    if (!tt_zi_valid(key, line)) return 0;
    data = tt_zi_find(key, &got, line);
    if (got == -1) tt_zi_missing(key, line);
    if (got < 0) return 0;
    z = tt_zi_load(data, got, line);
    tt_free(data);
    if (!z) return 0;
    z->key = tt_alloc((size_t)tt_size(0, key->len + 1, 1));
    memcpy(z->key, key->ptr, (size_t)key->len);
    z->key_len = key->len;
    tt_zi_register(z);
    return tt_zi_count;
}
