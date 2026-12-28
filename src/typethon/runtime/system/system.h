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


static const char *tt_env_lookup(tt_str *k) {
    char *name = tt_known_cstr(k);
    if (name == NULL) return NULL;
    const char *v = strchr(name, '=') ? NULL : getenv(name);
    tt_free(name);
    return v;
}

static tt_str tt_os_getenv_or(tt_str *k, tt_str *dflt, int line) {
    const char *v = tt_env_lookup(k);
    return v ? tt_outside_cstr(v, line) : tt_copy_str(dflt);
}

static tt_str tt_os_environ_item(tt_str *k, int line) {
    const char *v = tt_env_lookup(k);
    if (v) return tt_outside_cstr(v, line);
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
    if (getcwd(buf, sizeof buf)) return tt_outside_cstr(buf, line);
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
    char *c = tt_known_cstr(p);
    if (c == NULL) return false;
    struct stat st;
    int r = kind == S_IFLNK || kind == TT_ANY_LINK ? lstat(c, &st) : stat(c, &st);
    bool found = r == 0 && (kind <= 0 || (st.st_mode & S_IFMT) == (mode_t)kind);
    tt_free(c);
    return found;
}

static bool tt_path_isabs(tt_str *p) { return p->len > 0 && p->ptr[0] == '/'; }

static void tt_os_makedirs(tt_str *name, int mode, bool exist_ok, int line) {
    char *c = tt_path_of(name, "mkdir", line);
    if (!c) return;
    int64_t end = name->len;
    int err = 0;
    bool fresh = false;
    while (end > 1 && c[end - 1] == '/') end--;
    for (int64_t i = 1; i < end && !err; i++) {
        if (c[i] != '/' || c[i - 1] == '/') continue;
        c[i] = 0;
        struct stat st;
        bool missing = stat(c, &st) != 0;
        fresh = fresh || missing;
        if (missing && mkdir(c, 0777) != 0 && errno != EEXIST) {
            err = errno;
            tt_str prefix = tt_str_view(c, i);
            tt_raise_os(err, &prefix, line);
        }
        c[i] = '/';
    }
    bool done = fresh && c[end - 1] == '.' && c[end - 2] == '/';
    if (!err && !done && mkdir(c, mode) != 0) {
        err = errno;
        if (!exist_ok || !tt_path_stat(name, S_IFDIR)) tt_raise_os(err, name, line);
    }
    tt_free(c);
}

static void tt_os_kill(int pid, int sig, int line) {
    if (kill(pid, sig) != 0) tt_raise_os(errno, NULL, line);
}

static void tt_os_killpg(int group, int sig, int line) {
    if (killpg(group, sig) != 0) tt_raise_os(errno, NULL, line);
}

static void tt_os_remove(tt_str *path, const char *call, int line) {
    char *c = tt_path_of(path, call, line);
    if (!c) return;
    int rc = unlink(c);
    int err = errno;
    tt_free(c);
    if (rc != 0) tt_raise_os(err, path, line);
}

static void tt_os_exit(int status, int line) {
    if (!tt_unwinding) _exit(status);
}

static void tt_sys_by_line(bool on) {
    tt_out_flush();
    tt_out_by_line = on;
}

static void tt_sys_exit_none(int line) { tt_raise_empty(TT_SYSTEM_EXIT, line); }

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
    if (tt_seconds_refused(secs, "sleep length must be non-negative", line)) return;
    struct timespec ts = {(time_t)secs, (long)((secs - (double)(time_t)secs) * 1e9)};
    while (!tt_interrupted(line) && TT_WAITED(nanosleep(&ts, &ts)) != 0 && errno == EINTR) continue;
}

static void tt_time_put(tt_text *out, const char *f, size_t len, const struct tm *parts) {
    size_t n = 0;
    for (size_t cap = 256; n == 0 && cap / 256 <= len; cap *= 2) {
        char *buf = tt_alloc(cap);
        n = strftime(buf, cap, f, parts);
        tt_text_put(out, buf, n);
        tt_free(buf);
    }
}

static tt_str tt_time_format(tt_str *format, const struct tm *parts, int line) {
    tt_text out = {0};
    char *f = TT_PYTHON < 312 ? tt_text_cstr(format, line) : tt_cstr(format);
    if (!f) return tt_no_str();
    for (int64_t at = 0; at <= format->len;) {
        size_t len = strlen(f + at);
        tt_time_put(&out, f + at, len, parts);
        at += (int64_t)len + 1;
        if (at <= format->len) tt_text_put(&out, "", 1);
    }
    tt_free(f);
    return tt_outside_text(&out, line);
}

static tt_str tt_time_stamp(tt_str *format, int64_t seconds, int line) {
    time_t now = (time_t)seconds;
    struct tm parts;
    localtime_r(&now, &parts);
    return tt_time_format(format, &parts, line);
}

static tt_str tt_time_strftime(tt_str *format, int line) { return tt_time_stamp(format, (int64_t)time(NULL), line); }

#ifdef TT_MODULE
static PyObject *tt_py_running(bool process) {
    PyObject *loaded = process ? PyDict_GetItemString(PyImport_GetModuleDict(), "multiprocessing") : NULL;
    PyObject *module = process ? Py_XNewRef(loaded) : PyImport_ImportModule("threading");
    PyObject *one = module ? PyObject_CallMethod(module, process ? "current_process" : "current_thread", NULL) : NULL;
    PyObject *name = one ? PyObject_GetAttrString(one, "name") : NULL;
    Py_XDECREF(one);
    Py_XDECREF(module);
    return name;
}
#endif

static tt_str tt_log_running(bool process, int line) {
    (void)line;
    const char *text = process ? "MainProcess" : "MainThread";
#ifdef TT_MODULE
    tt_call kept = tt_leave_begin();
    PyObject *name = tt_py_running(process);
    const char *said = name ? PyUnicode_AsUTF8(name) : NULL;
    PyErr_Clear();
    if (said) text = said;
    tt_str r = tt_str_new(text, (int64_t)strlen(text));
    Py_XDECREF(name);
    tt_leave_end(kept);
    return r;
#else
    return tt_str_new(text, (int64_t)strlen(text));
#endif
}

static void tt_log_write(tt_str *text, int line) {
    (void)line;
    tt_out_flush();
    tt_write_error(text->ptr, (size_t)text->len);
}

static tt_printed *tt_log_streams;
static int64_t tt_log_count;

#ifndef TT_MODULE
static void tt_log_last(void) {
    while (tt_log_count) tt_drop_printed(&tt_log_streams[--tt_log_count]);
}
#endif

static int64_t tt_log_stream(int line) {
    void *out = tt_sink_now(line);
#ifdef TT_MODULE
    if (!out || out == Py_None) return -1;
#else
    tt_on_exit(tt_log_last);
#endif
    for (int64_t i = 0; i < tt_log_count; i++)
        if (tt_log_streams[i].at == out) return i;
    tt_printed *wider = realloc(tt_log_streams, (size_t)(tt_log_count + 1) * sizeof *wider);
    if (!wider) tt_out_of_memory();
    tt_log_streams = wider;
    tt_log_streams[tt_log_count].at = tt_sink_held(out);
    return tt_log_count++;
}

static void tt_log_put(tt_str *text, int64_t stream, int line) {
    (void)line;
    void *out = tt_log_streams[stream].at;
#ifdef TT_MODULE
    tt_call kept = tt_leave_begin();
    PyObject *said = PyUnicode_FromStringAndSize(text->ptr, (Py_ssize_t)text->len);
    PyObject *done = said ? PyObject_CallMethod(out, "write", "O", said) : NULL;
    if (done && PyObject_HasAttrString(out, "flush")) Py_SETREF(done, PyObject_CallMethod(out, "flush", NULL));
    Py_XDECREF(done);
    Py_XDECREF(said);
    tt_leave_end(kept);
    if (!done) tt_py_pass();
#else
    tt_text *was = tt_capture(NULL);
    tt_sink *around = tt_out_now;
    tt_out_now = out;
    tt_print_str(text);
    tt_out_now = around;
    tt_capture(was);
    tt_out_printed();
#endif
}
