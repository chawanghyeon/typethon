#include <dirent.h>
#include <time.h>
#ifndef _SC_NPROCESSORS_ONLN
#define _SC_NPROCESSORS_ONLN 58
#endif

static int tt_args_count;
static char **tt_args_values;

static void tt_args_set(int argc, char **argv) {
    tt_args_count = argc;
    tt_args_values = argv;
}

static tt_str tt_cstr_str(const char *s) { return tt_str_new(s, (int64_t)strlen(s)); }

static tt_str tt_cstr_view(const char *s) { return tt_ascii_view(s, (int64_t)strlen(s)); }

static const char *tt_env_lookup(tt_str *k) {
    if (memchr(k->ptr, 0, (size_t)k->len)) return NULL;
    char *name = tt_cstr(k);
    const char *v = getenv(name);
    tt_free(name);
    return v;
}

static tt_str tt_os_getenv_or(tt_str *k, tt_str *dflt) {
    const char *v = tt_env_lookup(k);
    return v ? tt_cstr_str(v) : tt_copy_str(dflt);
}

static tt_str tt_os_environ_item(tt_str *k, int line) {
    const char *v = tt_env_lookup(k);
    if (v) return tt_cstr_str(v);
    if (tt_unwinding) return tt_no_str();
    tt_text shown = {0};
    tt_path_repr(&shown, k);
    tt_raise_text(TT_KEY_ERROR, &shown, shown.len, line);
    tt_raised.key = TT_STR_KEY;
    tt_keep(&tt_raised.key_str, *k, line);
    return tt_no_str();
}

static tt_str tt_os_getcwd(int line) {
    char buf[4096];
    if (getcwd(buf, sizeof buf)) return tt_cstr_str(buf);
    tt_raise_os(errno, NULL, line);
    return tt_no_str();
}

static tt_str tt_path_join(tt_str *a, tt_str *b) {
    if (b->len > 0 && b->ptr[0] == '/') return tt_copy_str(b);
    if (a->len == 0 || a->ptr[a->len - 1] == '/') return tt_concat_str(a, b);
    tt_str sep = tt_ascii_view("/", 1);
    return tt_str_build((tt_str *[]){a, &sep, b}, 3);
}

static int64_t tt_path_slash(tt_str *p) {
    int64_t i = p->len;
    while (i > 0 && p->ptr[i - 1] != '/') i--;
    return i;
}

static tt_str tt_path_basename(tt_str *p) {
    int64_t i = tt_path_slash(p);
    return tt_str_new(p->ptr + i, p->len - i);
}

static tt_str tt_path_dirname(tt_str *p) {
    int64_t n = tt_path_slash(p);
    bool only_slashes = true;
    for (int64_t k = 0; k < n; k++) only_slashes = only_slashes && p->ptr[k] == '/';
    while (!only_slashes && n > 0 && p->ptr[n - 1] == '/') n--;
    return tt_str_new(p->ptr, n);
}

static int64_t tt_path_ext_at(tt_str *p) {
    int64_t sep = -1, dot = -1;
    for (int64_t i = 0; i < p->len; i++) {
        if (p->ptr[i] == '/') sep = i;
        if (p->ptr[i] == '.') dot = i;
    }
    for (int64_t k = sep + 1; dot > sep && k < dot; k++)
        if (p->ptr[k] != '.') return dot;
    return p->len;
}

enum { TT_ANY_LINK = -1 };

static bool tt_path_stat(tt_str *p, int kind) {
    if (memchr(p->ptr, 0, (size_t)p->len)) return false;
    char *c = tt_cstr(p);
    struct stat st;
    int r = kind == S_IFLNK || kind == TT_ANY_LINK ? lstat(c, &st) : stat(c, &st);
    bool found = r == 0 && (kind <= 0 || (st.st_mode & S_IFMT) == (mode_t)kind);
    tt_free(c);
    return found;
}

static bool tt_path_isabs(tt_str *p) { return p->len > 0 && p->ptr[0] == '/'; }

static void tt_os_makedirs(tt_str *name, int64_t mode, bool exist_ok, int line) {
    char *c = tt_path_cstr(name, line);
    if (!c) return;
    int64_t end = name->len;
    int err = 0;
    while (end > 1 && c[end - 1] == '/') end--;
    for (int64_t i = 1; i < end && !err; i++) {
        if (c[i] != '/' || c[i - 1] == '/') continue;
        c[i] = 0;
        struct stat st;
        if (stat(c, &st) != 0 && mkdir(c, 0777) != 0 && errno != EEXIST) {
            err = errno;
            tt_str prefix = tt_str_view(c, i);
            tt_raise_os(err, &prefix, line);
        }
        c[i] = '/';
    }
    if (!err && mkdir(c, (mode_t)mode) != 0) {
        err = errno;
        if (!exist_ok || !tt_path_stat(name, S_IFDIR)) tt_raise_os(err, name, line);
    }
    tt_free(c);
}

static void tt_os_kill(int64_t pid, int64_t sig, int line) {
    if (kill((pid_t)pid, (int)sig) != 0) tt_raise_os(errno, NULL, line);
}

static void tt_os_killpg(int64_t group, int64_t sig, int line) {
    if (killpg((pid_t)group, (int)sig) != 0) tt_raise_os(errno, NULL, line);
}

static void tt_os_remove(tt_str *path, int line) {
    char *c = tt_path_cstr(path, line);
    if (!c) return;
    int rc = unlink(c);
    int err = errno;
    tt_free(c);
    if (rc != 0) tt_raise_os(err, path, line);
}

static void tt_os_exit(int64_t status, int line) {
    if (tt_unwinding) return;
    if (status == (int64_t)(int)status) _exit((int)status);
    tt_raise(TT_OVERFLOW_ERROR, TT_NOT_C_INT, line);
}

static void tt_sys_exit_none(int line) {
    if (tt_unwinding) return;
    tt_raise(TT_SYSTEM_EXIT, "", line);
    tt_raised.key = TT_NO_ARGS;
}

static void tt_sys_exit_code(int64_t code, int line) {
    if (tt_unwinding) return;
    char text[24];
    tt_raise_key(TT_INT_KEY, code, tt_int_text(text, code), line);
    tt_raised.error = TT_SYSTEM_EXIT;
}

static void tt_sys_exit_text(tt_str *msg, int line) { tt_raise_str(TT_SYSTEM_EXIT, *msg, line); }

static int64_t tt_time_nanos(clockid_t id) {
    struct timespec ts;
    clock_gettime(id, &ts);
    return (int64_t)ts.tv_sec * 1000000000 + (int64_t)ts.tv_nsec;
}

static double tt_time_seconds(clockid_t id) { return (double)tt_time_nanos(id) / 1e9; }

static void tt_time_sleep(double secs, int line) {
    if (secs != secs) {
        tt_raise(TT_VALUE_ERROR, "Invalid value NaN (not a number)", line);
        return;
    }
    if (secs < 0) {
        tt_raise(TT_VALUE_ERROR, "sleep length must be non-negative", line);
        return;
    }
    if (secs > 9.2e18) {
        tt_raise(TT_OVERFLOW_ERROR, "timestamp too large to convert to C _PyTime_t", line);
        return;
    }
    struct timespec ts = {(time_t)secs, (long)((secs - (double)(time_t)secs) * 1e9)};
    while (nanosleep(&ts, &ts) != 0 && errno == EINTR) continue;
}

static tt_str tt_time_strftime(tt_str *format, int line) {
    char *f = tt_path_cstr(format, line);
    if (!f) return tt_no_str();
    time_t now = time(NULL);
    struct tm parts;
    localtime_r(&now, &parts);
    for (size_t cap = 256;; cap *= 2) {
        char *buf = tt_alloc(cap);
        size_t n = strftime(buf, cap, f, &parts);
        if (n > 0 || format->len == 0 || cap > ((size_t)1 << 20)) {
            tt_str r = tt_str_new(buf, (int64_t)n);
            tt_free(buf);
            tt_free(f);
            return r;
        }
        tt_free(buf);
    }
}

typedef struct {
    char *name;
    int64_t level;
} tt_log_entry;

static const char tt_log_default[] = "%(levelname)s:%(name)s:%(message)s";
static int64_t tt_log_root_level = 30;
static bool tt_log_ready, tt_log_stdout;
static char *tt_log_format;
static tt_log_entry *tt_log_entries;
static int64_t tt_log_count;

static bool tt_log_named(tt_str *name, const char *text) {
    return strlen(text) == (size_t)name->len && memcmp(text, name->ptr, (size_t)name->len) == 0;
}

static int64_t tt_log_level_of(tt_str *name) {
    tt_str n = *name;
    if (tt_log_named(name, "root")) return tt_log_root_level;
    for (;;) {
        for (int64_t i = 0; i < tt_log_count; i++)
            if (tt_log_named(&n, tt_log_entries[i].name) && tt_log_entries[i].level != 0) return tt_log_entries[i].level;
        while (n.len > 0 && n.ptr[n.len - 1] != '.') n.len--;
        if (n.len == 0) return tt_log_root_level;
        n.len--;
    }
}

static void tt_log_set_level(tt_str *name, int64_t level) {
    if (tt_unwinding) return;
    if (tt_log_named(name, "root")) {
        tt_log_root_level = level;
        return;
    }
    for (int64_t i = 0; i < tt_log_count; i++) {
        if (tt_log_named(name, tt_log_entries[i].name)) {
            tt_log_entries[i].level = level;
            return;
        }
    }
    tt_log_entries = realloc(tt_log_entries, sizeof(tt_log_entry) * (size_t)(tt_log_count + 1));
    if (!tt_log_entries) tt_out_of_memory();
    char *copy = malloc((size_t)name->len + 1);
    if (!copy) tt_out_of_memory();
    memcpy(copy, name->ptr, (size_t)name->len);
    copy[name->len] = 0;
    tt_log_entries[tt_log_count++] = (tt_log_entry){copy, level};
}

static int64_t tt_log_level_text(tt_str *s, int line) {
    static const struct {
        const char *name;
        int64_t level;
    } known[] = {{"CRITICAL", 50}, {"FATAL", 50}, {"ERROR", 40}, {"WARN", 30}, {"WARNING", 30}, {"INFO", 20}, {"DEBUG", 10}, {"NOTSET", 0}};
    for (size_t i = 0; i < sizeof known / sizeof known[0]; i++)
        if (tt_log_named(s, known[i].name)) return known[i].level;
    tt_text t = {0};
    tt_text_put(&t, "Unknown level: ", 15);
    tt_path_repr(&t, s);
    tt_raise_text(TT_VALUE_ERROR, &t, t.len, line);
    return -1;
}

static bool tt_log_enabled(tt_str *name, int64_t level) { return level >= tt_log_level_of(name); }

static void tt_log_basic(int64_t level, tt_str *format, bool to_stdout) {
    if (tt_log_ready) return;
    tt_log_ready = true;
    tt_log_stdout = to_stdout;
    if (level >= 0) tt_log_root_level = level;
    tt_log_format = malloc((size_t)format->len + 1);
    if (!tt_log_format) tt_out_of_memory();
    memcpy(tt_log_format, format->ptr, (size_t)format->len);
    tt_log_format[format->len] = 0;
}

static void tt_log_basic_text(tt_str *level, tt_str *format, bool to_stdout, int line) {
    if (tt_log_ready) return;
    tt_log_basic(tt_log_level_text(level, line), format, to_stdout);
}

static const char *tt_log_level_name(int64_t level, char buf[48]) {
    if (level == 50) return "CRITICAL";
    if (level == 40) return "ERROR";
    if (level == 30) return "WARNING";
    if (level == 20) return "INFO";
    if (level == 10) return "DEBUG";
    if (level == 0) return "NOTSET";
    snprintf(buf, 48, "Level %lld", (long long)level);
    return buf;
}

static void tt_log_stamp(char buf[48]) {
    struct timespec ts;
    struct tm parts;
    clock_gettime(CLOCK_REALTIME, &ts);
    time_t secs = ts.tv_sec;
    localtime_r(&secs, &parts);
    size_t n = strftime(buf, 32, "%Y-%m-%d %H:%M:%S", &parts);
    snprintf(buf + n, 8, ",%03d", (int)(ts.tv_nsec / 1000000) % 1000);
}

static bool tt_log_is(const char *p, size_t n, const char *name) { return strlen(name) == n && memcmp(p, name, n) == 0; }

static tt_str tt_log_value(const char *p, size_t n, tt_str *name, int64_t level, tt_str *msg, char buf[48]) {
    if (tt_log_is(p, n, "message")) return *msg;
    if (tt_log_is(p, n, "name")) return *name;
    if (tt_log_is(p, n, "levelno")) return tt_int_text(buf, level);
    if (tt_log_is(p, n, "process")) return tt_int_text(buf, (int64_t)getpid());
    if (tt_log_is(p, n, "levelname")) {
        return tt_cstr_view(tt_log_level_name(level, buf));
    }
    if (tt_log_is(p, n, "asctime")) {
        tt_log_stamp(buf);
        return tt_cstr_view(buf);
    }
    return tt_cstr_view(tt_log_is(p, n, "processName") ? "MainProcess" : "MainThread");
}

static void tt_log_pad(tt_text *t, tt_str *value, bool left, int64_t width) {
    int64_t pad = width - tt_count_chars(value->ptr, value->len);
    for (int64_t i = 0; i < pad && !left; i++) tt_text_put(t, " ", 1);
    tt_text_put(t, value->ptr, (size_t)value->len);
    for (int64_t i = 0; i < pad && left; i++) tt_text_put(t, " ", 1);
}

static void tt_log_field(tt_text *t, const char **at, tt_str *name, int64_t level, tt_str *msg) {
    const char *p = *at + 2;
    const char *close = strchr(p, ')');
    char buf[48];
    tt_str value = tt_log_value(p, (size_t)(close - p), name, level, msg, buf);
    p = close + 1;
    bool left = *p == '-';
    if (left) p++;
    int64_t width = 0;
    while (*p >= '0' && *p <= '9') width = width * 10 + (*p++ - '0');
    tt_log_pad(t, &value, left, width);
    *at = p;
}

static void tt_log_line(tt_text *t, tt_str *name, int64_t level, tt_str *msg) {
    for (const char *f = tt_log_format; *f; f++) {
        if (f[0] == '%' && f[1] == '%') {
            tt_text_put(t, "%", 1);
            f++;
        } else if (f[0] == '%' && f[1] == '(') {
            tt_log_field(t, &f, name, level, msg);
        } else {
            tt_text_put(t, f, 1);
        }
    }
}

static void tt_log_write(tt_text *text) {
    if (tt_log_ready && tt_log_stdout) {
        tt_text *was = tt_capture(NULL);
        tt_out_put(text->ptr, text->len);
        tt_capture(was);
        tt_out_printed();
        return;
    }
    tt_out_flush();
    tt_write_error(text->ptr, text->len);
}

static void tt_log_emit(tt_str *name, int64_t level, tt_str *msg, bool root_call) {
    if (root_call && !tt_log_ready) {
        tt_str format = tt_ascii_view(tt_log_default, (int64_t)sizeof tt_log_default - 1);
        tt_log_basic(-1, &format, false);
    }
    if (level < tt_log_level_of(name) || (!tt_log_ready && level < 30)) return;
    tt_text text = {0};
    if (tt_log_format) tt_log_line(&text, name, level, msg);
    else tt_text_put(&text, msg->ptr, (size_t)msg->len);
    tt_text_put(&text, "\n", 1);
    tt_log_write(&text);
    tt_free(text.ptr);
}
