#include <sys/stat.h>

static char *tt_send_path(const tt_str *path) {
    char *p = tt_alloc((size_t)tt_size(1, path->len, 1));
    if (path->len > 0) memcpy(p, path->ptr, (size_t)path->len);
    p[path->len] = 0;
    return p;
}

static int64_t tt_web_file_size(tt_str *path, int line) {
    (void)line;
    char *p = tt_send_path(path);
    struct stat st;
    int64_t found = -3;
    if (stat(p, &st) != 0) found = errno == ENOENT ? -1 : -3;
    else if (S_ISREG(st.st_mode)) found = (int64_t)st.st_size;
    else if (S_ISDIR(st.st_mode)) found = -2;
    tt_free(p);
    return found;
}

static bool tt_send_stat(tt_str *path, struct stat *st) {
    char *p = tt_send_path(path);
    bool found = stat(p, st) == 0;
    tt_free(p);
    return found;
}

static void tt_send_mtime(const struct stat *st, int64_t *sec, int64_t *nsec) {
#ifdef __APPLE__
    *sec = (int64_t)st->st_mtime;
    *nsec = (int64_t)st->st_mtimensec;
#else
    *sec = (int64_t)st->st_mtim.tv_sec;
    *nsec = (int64_t)st->st_mtim.tv_nsec;
#endif
}

static bool tt_send_modified(tt_str *path, struct stat *st, int64_t *sec, int64_t *nsec) {
    if (!tt_send_stat(path, st)) return false;
    tt_send_mtime(st, sec, nsec);
    return true;
}

static void tt_send_hex(const unsigned char *bytes, int64_t n, char *out) {
    static const char digits[] = "0123456789abcdef";
    for (int64_t i = 0; i < n; i++) {
        out[i * 2] = digits[bytes[i] >> 4];
        out[i * 2 + 1] = digits[bytes[i] & 15];
    }
    out[n * 2] = 0;
}

static tt_bytes tt_digest_hash(tt_str *name, tt_bytes *data, int line);

static tt_str tt_send_header(tt_str *path, bool etag) {
    struct stat st;
    int64_t sec = 0, nsec = 0;
    if (!tt_send_modified(path, &st, &sec, &nsec)) return tt_no_str();
    char number[64], message[128], text[48];
    if (!etag) {
        if ((nsec + 500) / 1000 >= 1000000) sec += 1;
        return tt_str_new(text, tt_http_time(text, sizeof text, (time_t)sec));
    }
    tt_str shown = tt_float_text(number, (double)sec + (double)nsec * 1e-9);
    int n = snprintf(message, sizeof message, "%.*s-%lld", (int)shown.len, shown.ptr, (long long)st.st_size);
    tt_str md5 = tt_str_view("md5", 3);
    tt_bytes shown_bytes = tt_bytes_new(message, n), digest = tt_digest_hash(&md5, &shown_bytes, 0);
    tt_send_hex((const unsigned char *)digest.ptr, 16, text + 1);
    tt_drop_bytes(&shown_bytes);
    tt_drop_bytes(&digest);
    text[0] = '"';
    text[33] = '"';
    return tt_str_new(text, 34);
}

static tt_str tt_web_file_etag(tt_str *path, int line) {
    (void)line;
    return tt_send_header(path, true);
}

static tt_str tt_web_file_date(tt_str *path, int line) {
    (void)line;
    return tt_send_header(path, false);
}

static tt_bytes tt_web_file_range(tt_str *path, int64_t start, int64_t end, int line) {
    (void)line;
    char *p = tt_send_path(path);
    FILE *f = fopen(p, "rb");
    tt_free(p);
    if (f == NULL) return tt_bytes_new("", 0);
    if (end <= start || fseeko(f, (off_t)start, SEEK_SET) != 0) {
        fclose(f);
        return tt_bytes_new("", 0);
    }
    char *data = tt_alloc((size_t)tt_size(0, end - start, 1));
    int64_t got = (int64_t)fread(data, 1, (size_t)(end - start), f);
    fclose(f);
    tt_bytes out = got == 0 ? tt_bytes_new("", 0) : tt_bytes_new(data, got);
    tt_free(data);
    return out;
}

static tt_str tt_web_quote_path(tt_str *text, int line) {
    (void)line;
    tt_text out = {0};
    tt_url_quote(text->ptr, text->len, "/", &out);
    return tt_text_take(&out);
}

static tt_str tt_web_random_hex(int64_t n, int line) {
    (void)line;
    unsigned char bytes[64] = {0};
    if (n > 32) n = 32;
    FILE *f = fopen("/dev/urandom", "rb");
    size_t got = f != NULL ? fread(bytes, 1, (size_t)n, f) : 0;
    if (f != NULL) fclose(f);
    for (int64_t i = (int64_t)got; i < n; i++) bytes[i] = (unsigned char)rand();
    char text[72];
    tt_send_hex(bytes, n, text);
    return tt_str_new(text, n * 2);
}

static int64_t tt_web_http_seconds(tt_str *text, int line) {
    (void)line;
    char buf[64], day[8], mon[8], zone[8];
    if (text->len >= (int64_t)sizeof buf) return -1;
    memcpy(buf, text->ptr, (size_t)text->len);
    buf[text->len] = 0;
    int d = 0, y = 0, h = 0, mi = 0, s = 0, month = -1;
    if (sscanf(buf, "%3s, %d %3s %d %d:%d:%d %3s", day, &d, mon, &y, &h, &mi, &s, zone) != 8) return -1;
    static const char names[] = "JanFebMarAprMayJunJulAugSepOctNovDec";
    for (int i = 0; i < 12; i++)
        if (strncasecmp(mon, names + i * 3, 3) == 0) month = i + 1;
    if (month < 0) return -1;
    int64_t year = y - (month <= 2 ? 1 : 0);
    int64_t era = (year >= 0 ? year : year - 399) / 400, yoe = year - era * 400;
    int64_t doy = (153 * ((month + 9) % 12) + 2) / 5 + d - 1;
    int64_t days = era * 146097 + yoe * 365 + yoe / 4 - yoe / 100 + doy - 719468;
    return days * 86400 + h * 3600 + mi * 60 + s;
}

static size_t tt_send_normal(const char *in, size_t n, bool absolute, char *out) {
    const char *starts[256];
    size_t sizes[256], depth = 0, at = 0;
    for (size_t i = 0; i <= n;) {
        size_t j = i;
        while (j < n && in[j] != '/') j++;
        size_t len = j - i;
        bool dots = len == 2 && in[i] == '.' && in[i + 1] == '.';
        bool plain = depth > 0 && !(sizes[depth - 1] == 2 && starts[depth - 1][0] == '.' && starts[depth - 1][1] == '.');
        bool skipped = len == 0 || (len == 1 && in[i] == '.') || (dots && absolute && depth == 0);
        if (dots && plain) depth--;
        else if (!skipped && depth < 256) {
            starts[depth] = in + i;
            sizes[depth++] = len;
        }
        i = j + 1;
    }
    for (size_t k = 0; k < depth; k++) {
        if (absolute || k > 0) out[at++] = '/';
        memcpy(out + at, starts[k], sizes[k]);
        at += sizes[k];
    }
    if (at == 0) out[at++] = absolute ? '/' : '.';
    out[at] = 0;
    return at;
}

static bool tt_send_resolved(const char *path, char *out) {
    char resolved[4200];
    if (realpath(path, resolved) == NULL) return false;
    snprintf(out, 4200, "%s", resolved);
    return true;
}

static void tt_send_absolute(const char *path, char *out) {
    char here[2100], joined[4200];
    char *cwd = getcwd(here, sizeof here);
    snprintf(joined, sizeof joined, "%s/%s", path[0] == '/' || cwd == NULL ? "" : cwd, path);
    tt_send_normal(joined, strlen(joined), true, out);
}

static tt_str tt_web_static_lookup(tt_str *directory, tt_str *raw, bool follow, int line) {
    (void)line;
    bool bad = memchr(raw->ptr, 0, (size_t)raw->len) != NULL || memchr(directory->ptr, 0, (size_t)directory->len) != NULL;
    if (bad || raw->len > 2000 || directory->len > 2000 || directory->len == 0) return tt_no_str();
    char relative[4200], joined[4200], full[4200], base[4200];
    size_t n = tt_send_normal(raw->ptr, (size_t)raw->len, false, relative);
    if (relative[0] == '\\') return tt_no_str();
    snprintf(joined, sizeof joined, "%.*s/%.*s", (int)directory->len, directory->ptr, (int)n, relative);
    snprintf(base, sizeof base, "%.*s", (int)directory->len, directory->ptr);
    bool resolved = true;
    if (follow) {
        tt_send_absolute(joined, full);
        tt_send_absolute(base, joined);
    } else {
        resolved = tt_send_resolved(joined, full) && tt_send_resolved(base, joined);
    }
    if (!resolved) return tt_no_str();
    snprintf(base, sizeof base, "%s", joined);
    size_t k = strlen(base);
    bool inside = strcmp(full, base) == 0 || (strncmp(full, base, k) == 0 && (full[k] == '/' || base[k - 1] == '/'));
    return inside ? tt_str_new(full, (int64_t)strlen(full)) : tt_no_str();
}
