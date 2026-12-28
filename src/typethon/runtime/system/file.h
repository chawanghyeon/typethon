#include <fcntl.h>
#include <sys/stat.h>

enum { TT_FILE_NONE, TT_FILE_DISK, TT_FILE_STDIN, TT_FILE_STDOUT, TT_FILE_STDERR };
enum { TT_FILE_CHUNK = 8192 };

typedef struct {
    FILE *fp;
    char *data;
    tt_text ahead;
    int64_t len, pos, errors, start, size, changed, changed_nanos;
    int kind;
    bool readable, writable, closed, loaded, stalls, raw, returns, binary, append, plain, iterating, piped, both;
    bool headed, exact, prints, apart;
    tt_printed late;
    tt_str name;
    int64_t codec;
    tt_str (*decode)(tt_bytes *s, int64_t codec, int64_t errors, int line);
    tt_bytes (*encode)(tt_str *s, int64_t codec, int64_t errors, int line);
} tt_file;
typedef tt_file tt_bfile;
#define tt_drop_bfile tt_drop_file
#define tt_copy_bfile tt_copy_file

#ifdef __APPLE__
#define TT_FS_NANOS(st, which) (st).st_##which##espec.tv_nsec
#else
#define TT_FS_NANOS(st, which) (st).st_##which.tv_nsec
#endif

static tt_file tt_std_stream(int64_t which) {
    tt_file f = {0};
    f.apart = which > 8;
    which %= 9;
    f.binary = which > 2;
    f.prints = which > 5;
    which %= 3;
    f.kind = which == 0 ? TT_FILE_STDIN : which == 1 ? TT_FILE_STDOUT : TT_FILE_STDERR;
    f.fp = which == 0 ? stdin : NULL;
    f.readable = which == 0;
    f.writable = which != 0;
#ifndef TT_MODULE
    if (f.apart && f.kind == TT_FILE_STDOUT) f.late.at = tt_sink_held(tt_out_now);
#endif
    return f;
}

static int tt_file_sent(tt_file *f) {
    int fd = fileno(f->fp), why = 0;
    size_t sent = 0;
    while (sent < f->ahead.len && !why) {
        ssize_t n = TT_WAITED(write(fd, f->ahead.ptr + sent, tt_io_most(f->ahead.len - sent)));
        if (n > 0) sent += (size_t)n;
        else if (n == 0 || errno != EINTR) why = n == 0 ? EIO : errno;
    }
    if (f->ahead.len) f->start = lseek(fd, 0, SEEK_CUR);
    f->ahead.len = 0;
    return why;
}

static bool tt_file_late(tt_file *f, int line);

static void tt_file_left(tt_file *f) {
    tt_suspended kept = tt_close_begin();
    tt_unwinding = false;
    (void)tt_file_late(f, 0);
    tt_close_end(kept);
    tt_sink_shut(&f->late, 0);
}

static void tt_drop_file(tt_file *f) {
    if (f->kind == TT_FILE_DISK && f->fp) {
        if (f->late.at) tt_file_left(f);
        if (f->both) (void)tt_file_sent(f);
        TT_WAITED(fclose(f->fp));
    }
    tt_free(f->data);
    tt_free(f->ahead.ptr);
    if (f->name.ptr) tt_drop_str(&f->name);
    tt_drop_printed(&f->late);
    *f = (tt_file){0};
}

static tt_file tt_copy_file(tt_file *f) {
    (void)f;
    return (tt_file){0};
}

static tt_error tt_errno_kind(int e) {
    switch (e) {
    case ENOENT: return TT_FILE_NOT_FOUND_ERROR;
    case EEXIST: return TT_FILE_EXISTS_ERROR;
    case EACCES:
    case EPERM: return TT_PERMISSION_ERROR;
    case EISDIR: return TT_IS_A_DIRECTORY_ERROR;
    case ENOTDIR: return TT_NOT_A_DIRECTORY_ERROR;
    case ECONNABORTED: return TT_CONNECTION_ABORTED_ERROR;
    case ECONNREFUSED: return TT_CONNECTION_REFUSED_ERROR;
    case ECONNRESET: return TT_CONNECTION_RESET_ERROR;
    case EPIPE:
    case ESHUTDOWN: return TT_BROKEN_PIPE_ERROR;
    case ESRCH: return TT_PROCESS_LOOKUP_ERROR;
    case EAGAIN:
    case EALREADY:
    case EINPROGRESS: return TT_BLOCKING_I_O_ERROR;
    case ETIMEDOUT: return TT_TIMEOUT_ERROR;
    default: return TT_O_S_ERROR;
    }
}

static void tt_path_repr(tt_text *t, tt_str *path) {
    tt_text *was = tt_capture(t);
    tt_repr_str(path);
    tt_capture(was);
}

static void tt_raise_os_paths(int e, tt_str *path, tt_str *second, int line) {
    if (tt_unwinding) return;
    tt_text t = {0};
    char head[96];
    int n = snprintf(head, sizeof head, "[Errno %d] %s", e, strerror(e));
    tt_text_put(&t, head, (size_t)n);
    if (path) {
        tt_text_put(&t, ": ", 2);
        tt_path_repr(&t, path);
    }
    if (second) {
        tt_text_put(&t, " -> ", 4);
        tt_path_repr(&t, second);
    }
    tt_raise_text(tt_errno_kind(e), &t, t.len, line);
    tt_raised.key = path ? TT_PATH_KEY : TT_ERRNO_KEY;
    tt_raised.key_int = e;
    if (path) tt_keep(&tt_raised.key_str, *path, line);
    if (second) TT_GIVE("(iss#Os#)", e, strerror(e), path->ptr, path->len, Py_None, second->ptr, second->len);
    else if (path) TT_GIVE("(iss#)", e, strerror(e), path->ptr, path->len);
    else TT_GIVE("(is)", e, strerror(e));
}

static tt_str tt_past_errno(tt_str said) {
    char *end = memchr(said.ptr, ']', (size_t)said.len);
    return end ? tt_str_view(end + 2, said.len - (end + 2 - said.ptr)) : said;
}

static tt_str tt_errno_reason(tt_exception *e) {
    if (e->key != TT_ERRNO_KEY || e->outside) return tt_outside_said(TT_STRERROR(e));
    tt_str why = tt_past_errno(e->text);
    return tt_copy_str(&why);
}

static void tt_raise_numbered(tt_error error, int code, tt_str why, int line) {
    if (tt_unwinding) return;
    tt_text said = {0};
    char head[32];
    int n = snprintf(head, sizeof head, "[Errno %d] ", code);
    tt_text_put(&said, head, (size_t)n);
    tt_text_put(&said, why.ptr, (size_t)why.len);
    tt_raise_text(error, &said, said.len, line);
    tt_raised.key = TT_ERRNO_KEY;
    tt_raised.key_int = code;
    TT_GIVE("(is#)", code, why.ptr, why.len);
}

static void tt_fs_refuse(int code, tt_str *why, int line) { tt_raise_numbered(tt_errno_kind(code), code, *why, line); }

static void tt_raise_os(int e, tt_str *path, int line) { tt_raise_os_paths(e, path, NULL, line); }

static char tt_mode_kind(char mode) { return (char)(mode | 96); }

static bool tt_updates(char mode) { return strchr("uoec", tt_mode_kind(mode)) != NULL; }

static FILE *tt_open_update(const char *name, char mode) {
    char kind = tt_mode_kind(mode);
    int made = kind == 'u' ? 0 : kind == 'o' ? O_CREAT | O_TRUNC : kind == 'e' ? O_CREAT | O_APPEND : O_CREAT | O_EXCL;
    int fd = TT_WAITED(open(name, O_RDWR | O_CLOEXEC | made, 0666));
    FILE *fp = fd < 0 ? NULL : fdopen(fd, "r+");
    if (fd >= 0 && !fp) TT_WAITED(close(fd));
    return fp;
}

static tt_file tt_file_over(FILE *fp, char mode, tt_str name, bool stalls, int line) {
    tt_file f = {0};
    f.stalls = stalls;
    f.fp = fp;
    f.name = name;
    f.kind = TT_FILE_DISK;
    char kind = tt_mode_kind(mode);
    f.both = tt_updates(mode);
    f.readable = f.both || kind == 'r';
    f.writable = f.both || !f.readable;
    f.raw = mode < 'a';
    f.returns = mode < 'A';
    f.append = kind == 'a' || kind == 'e';
    if (f.append && !f.both) fseeko(fp, 0, SEEK_END);
    if (!f.both) return f;
    f.start = lseek(fileno(fp), 0, f.append ? SEEK_END : SEEK_CUR);
    f.headed = f.start != 0;
    if (f.start >= 0) return f;
    TT_WAITED(fclose(fp));
    tt_drop_str(&f.name);
    tt_raise(TT_UNSUPPORTED_OPERATION, "File or stream is not seekable.", line);
    return (tt_file){0};
}

static bool tt_file_fd_refused(int64_t fd, int line) {
    const char *huge = "expected str, bytes or os.PathLike object, not int";
    if (tt_beyond(fd, INT32_MIN, INT32_MAX, TT_TYPE_ERROR, huge, huge, line)) return true;
    if (fd < 0) tt_raise(TT_VALUE_ERROR, "negative file descriptor", line);
    return fd < 0;
}

static tt_file tt_file_open_fd(int64_t fd, char mode, bool binary, int line) {
    if (tt_file_fd_refused(fd, line)) return (tt_file){0};
    char digits[24];
    const char *how = tt_updates(mode) ? "r+" : tt_mode_kind(mode) == 'r' ? "r" : mode == 'a' ? "a" : "w";
    FILE *fp = fdopen((int)fd, how);
    if (!fp) {
        tt_raise_os(errno, NULL, line);
        return (tt_file){0};
    }
    struct stat info;
    bool stalls = fstat((int)fd, &info) != 0 || !S_ISREG(info.st_mode);
    int n = snprintf(digits, sizeof digits, "%lld", (long long)fd);
    tt_file f = tt_file_over(fp, mode, tt_str_new(digits, n), stalls, line);
    f.binary = binary;
    return f;
}

static tt_file tt_file_open(tt_str *path, char mode, int line) {
    char *name = tt_path_cstr(path, line);
    if (!name) return (tt_file){0};
    const char *how = tt_mode_kind(mode) == 'r' ? "r" : mode == 'w' ? "w" : mode == 'a' ? "a" : "wx";
    FILE *fp = tt_updates(mode) ? tt_open_update(name, mode) : TT_WAITED(fopen(name, how));
    int err = errno;
    struct stat info = {0};
    if (fp && fstat(fileno(fp), &info) == 0 && S_ISDIR(info.st_mode)) {
        TT_WAITED(fclose(fp));
        fp = NULL;
        err = EISDIR;
    }
    tt_free(name);
    if (!fp) {
        tt_raise_os(err, path, line);
        return (tt_file){0};
    }
    return tt_file_over(fp, mode, tt_copy_str(path), !S_ISREG(info.st_mode), line);
}

static tt_file tt_file_open_decoding(tt_str *path, char mode, int64_t errors, int line) {
    tt_file f = tt_file_open(path, mode, line);
    f.errors = errors;
    return f;
}

static tt_file tt_bfile_open(tt_str *path, char mode, int line) {
    tt_file f = tt_file_open_decoding(path, mode, 0, line);
    f.binary = true;
    return f;
}

static bool tt_file_open_yet(tt_file *f, const char *why, int line) {
    if (!f->closed && f->kind != TT_FILE_NONE) return true;
    tt_raise(TT_VALUE_ERROR, why, line);
    return false;
}

static bool tt_file_usable(tt_file *f, const char *binary_text, int line) {
    const char *why = f->binary ? binary_text : "I/O operation on closed file.";
    return tt_file_open_yet(f, why, line) && tt_file_late(f, line);
}

static bool tt_file_queried(tt_file *f, int line) { return tt_file_open_yet(f, "I/O operation on closed file", line); }

static bool tt_file_lets(bool lets, const char *lacking, int line) {
    if (!lets) tt_raise(TT_UNSUPPORTED_OPERATION, lacking, line);
    return lets;
}

static bool tt_file_reading(tt_file *f, const char *binary_text, int line) {
    return tt_file_usable(f, binary_text, line) && tt_file_lets(f->readable, "not readable", line);
}

static int64_t tt_universal_newlines(char *s, int64_t n) {
    int64_t out = 0;
    for (int64_t i = 0; i < n; i++) {
        if (s[i] != '\r') {
            s[out++] = s[i];
            continue;
        }
        s[out++] = '\n';
        if (i + 1 < n && s[i + 1] == '\n') i++;
    }
    return out;
}

static char *tt_file_recoded(tt_file *f, char *buf, int64_t *len, int line) {
    tt_bytes read = {.len = *len, .ptr = buf};
    int64_t codec = f->start && f->codec == TT_UTF8_SIG_CODEC ? TT_UTF8_CODEC : f->codec;
    tt_str text = f->decode(&read, codec, f->errors, line);
    if (!tt_unwinding) {
        bool changed = f->loaded ? !f->exact : f->errors != TT_STRICT_ERRORS || f->codec == TT_UTF16_CODEC;
        f->exact = !changed && (f->raw || !memchr(text.ptr, '\r', (size_t)text.len));
        *len = text.len;
        if (text.len) memcpy(buf = tt_realloc(buf, (size_t)text.len), text.ptr, (size_t)text.len);
    }
    tt_drop_str(&text);
    if (!tt_unwinding) return buf;
    tt_free(buf);
    return NULL;
}

static char *tt_file_decoded(tt_file *f, char *buf, int64_t *len, int line) {
    if (f->decode) return tt_file_recoded(f, buf, len, line);
    if (f->errors == TT_STRICT_ERRORS) {
        if (f->binary || tt_decodes(buf, *len, line)) return buf;
        tt_free(buf);
        return NULL;
    }
    tt_bytes read = {.ptr = buf, .len = *len};
    tt_text out = {0};
    tt_decode_into(&out, &read, TT_UTF8_CODEC, f->errors, line);
    tt_free(buf);
    *len = (int64_t)out.len;
    return out.ptr ? out.ptr : tt_alloc(1);
}

static void tt_file_look(tt_file *f) {
    struct stat now = {0};
    if (fstat(fileno(f->fp), &now) != 0) return;
    f->size = now.st_size;
    f->changed = now.st_mtime;
    f->changed_nanos = TT_FS_NANOS(now, mtim);
}

static void tt_file_forget(tt_file *f, int64_t to) {
    tt_free(f->data);
    f->data = NULL;
    f->loaded = f->plain = false;
    f->len = f->pos = 0;
    f->start = to;
}

static bool tt_update_send(tt_file *f, int line) {
    int why = tt_file_sent(f);
    if (why) tt_raise_os(why, NULL, line);
    return !why;
}

static int64_t tt_update_spot(tt_file *f, int line) {
    if (!f->loaded || f->binary || f->pos == 0) return f->start + f->pos;
    if (f->pos == f->len || f->size - f->start <= TT_FILE_CHUNK) return lseek(fileno(f->fp), 0, SEEK_CUR);
    const char *why = "writing after a part of a text file was read needs a `seek` first, as `f.seek(f.tell())`";
    tt_raise(TT_O_S_ERROR, why, line);
    return -1;
}

static bool tt_update_turn(tt_file *f, int line) {
    if (!f->loaded) return true;
    int64_t at = f->append && !f->binary ? lseek(fileno(f->fp), 0, SEEK_END) : tt_update_spot(f, line);
    if (at < 0) return false;
    lseek(fileno(f->fp), (off_t)at, SEEK_SET);
    tt_file_forget(f, at);
    return true;
}

static char *tt_file_rest(tt_file *f, int64_t *read_to, int line) {
    int64_t cap = 0, len = 0;
    char *buf = NULL;
    ssize_t got = 1;
    while (got > 0 || (got < 0 && errno == EINTR && !tt_interrupted(line))) {
        if (len == cap) {
            cap = tt_grown(cap, len + 1, 4096);
            buf = tt_realloc(buf, (size_t)cap);
        }
        got = TT_WAITED(read(fileno(f->fp), buf + len, tt_io_most((cap - len))));
        if (got > 0) len += got;
    }
    if (got < 0) {
        if (!tt_unwinding) tt_raise_os(errno, NULL, line);
        tt_free(buf);
        return NULL;
    }
    f->plain = f->plain && (f->binary || !memchr(buf, '\r', (size_t)len));
    buf = tt_file_decoded(f, buf, &len, line);
    if (buf) *read_to = f->raw || f->plain ? len : tt_universal_newlines(buf, len);
    return buf;
}

static bool tt_file_load(tt_file *f, int line) {
    if (f->both && !tt_update_send(f, line)) return false;
    if (f->loaded && f->pos < f->len) return true;
    if (f->loaded) tt_file_forget(f, lseek(fileno(f->fp), 0, SEEK_CUR));
    tt_file_look(f);
    f->plain = !f->decode && (f->binary || f->errors == TT_STRICT_ERRORS);
    f->data = tt_file_rest(f, &f->len, line);
    f->loaded = f->data != NULL;
    return f->loaded;
}

static bool tt_file_grown(tt_file *f, int line) {
    int64_t more = 0;
    char *rest = tt_file_rest(f, &more, line);
    bool known = rest != NULL;
    if (known && more) {
        f->data = tt_realloc(f->data, (size_t)tt_size(f->len, more, 1));
        memcpy(f->data + f->len, rest, (size_t)more);
        f->len += more;
    }
    tt_free(rest);
    return known;
}

static int tt_stdin_byte(int line) {
    int c = TT_WAITED(getc(stdin));
    while (c == EOF && !tt_interrupted(line) && ferror(stdin) && errno == EINTR) {
        clearerr(stdin);
        c = TT_WAITED(getc(stdin));
    }
    if (c == EOF && ferror(stdin) && !tt_unwinding) tt_raise_os(errno, NULL, line);
    if (c == EOF && tt_unwinding) clearerr(stdin);
    return c;
}

static int tt_stdin_getc(int line) {
    int c = tt_stdin_byte(line);
    if (c != '\r') return c;
    int next = tt_stdin_byte(line);
    if (next != '\n' && next != EOF) ungetc(next, stdin);
    return '\n';
}

static tt_str tt_stdin_text(bool whole, int64_t most, int line) {
    tt_text t = {0};
    int follow = 0;
    for (int64_t n = 0; n != most;) {
        int c = tt_stdin_getc(line);
        if (c == EOF) break;
        char byte = (char)c;
        tt_text_put(&t, &byte, 1);
        if (byte == '\n' && !whole) break;
        follow = follow ? follow - 1 : c >= 0xF0 ? 3 : c >= 0xE0 ? 2 : c >= 0xC0 ? 1 : 0;
        n += follow == 0;
    }
    return tt_outside_text(&t, line);
}

static tt_bytes tt_stdin_bytes(bool whole, int64_t most, int line) {
    tt_text t = {0};
    for (int64_t n = 0; n != most; n++) {
        int c = tt_stdin_byte(line);
        if (c == EOF) break;
        char byte = (char)c;
        tt_text_put(&t, &byte, 1);
        if (byte == '\n' && !whole) break;
    }
    tt_bytes r = tt_bytes_new(t.ptr, (int64_t)t.len);
    tt_free(t.ptr);
    return r;
}

static bool tt_pipe_more(tt_file *f, bool *ended, int line) {
    char part[16384];
    ssize_t got = -1;
    while (got < 0) {
        got = TT_WAITED(read(fileno(f->fp), part, sizeof part));
        if (got <= 0 && tt_interrupted(line)) return false;
        if (got < 0 && errno != EINTR) {
            tt_raise_os(errno, NULL, line);
            return false;
        }
    }
    *ended = got == 0;
    tt_text_put(&f->ahead, part, (size_t)got);
    return true;
}

static int64_t tt_pipe_whole(const tt_file *f, bool ended) {
    int64_t n = (int64_t)f->ahead.len, back = 1;
    const char *at = f->ahead.ptr;
    if (ended || f->binary || n == 0) return n;
    if (f->decode) return 0;
    if (at[n - 1] == '\r') return n - 1;
    while (back < 4 && back < n && (at[n - back] & 0xC0) == 0x80) back++;
    unsigned char lead = (unsigned char)at[n - back];
    int64_t wants = lead >= 0xF0 ? 4 : lead >= 0xE0 ? 3 : lead >= 0xC0 ? 2 : 1;
    return wants > back ? n - back : n;
}

static bool tt_pipe_release(tt_file *f, int64_t n, int line) {
    char *raw = tt_alloc((size_t)tt_size(1, n, 1));
    memcpy(raw, f->ahead.ptr, (size_t)n);
    f->ahead.len -= (size_t)n;
    memmove(f->ahead.ptr, f->ahead.ptr + n, f->ahead.len);
    raw = tt_file_decoded(f, raw, &n, line);
    if (!raw) return false;
    if (!f->raw && !f->binary) n = tt_universal_newlines(raw, n);
    int64_t left = f->len - f->pos;
    char *data = tt_alloc((size_t)tt_size(left, n + 1, 1));
    if (left) memcpy(data, f->data + f->pos, (size_t)left);
    memcpy(data + left, raw, (size_t)n);
    tt_free(raw);
    tt_free(f->data);
    f->data = data;
    f->len = left + n;
    f->pos = 0;
    return true;
}

static char *tt_file_line_end(tt_file *f, int64_t n) {
    char *at = f->data + f->pos, *stop = at + n;
    if (!f->returns) return memchr(at, '\n', (size_t)n);
    while (at < stop && *at != '\n' && *at != '\r') at++;
    if (at == stop) return NULL;
    return *at == '\r' && at + 1 < stop && at[1] == '\n' ? at + 1 : at;
}

static bool tt_pipe_enough(tt_file *f, bool whole, int64_t most) {
    int64_t left = f->len - f->pos;
    if (left && !whole && tt_file_line_end(f, left)) return true;
    if (most < 0) return false;
    if (f->binary || left < most) return left >= most;
    int64_t chars = 0;
    for (int64_t i = f->pos; i < f->len; i++) chars += (f->data[i] & 0xC0) != 0x80;
    return chars >= most;
}

static bool tt_pipe_waits(const tt_file *f, bool whole, int64_t most) {
    if (most >= 0 || f->ahead.len == 0) return false;
    return whole || !(memchr(f->ahead.ptr, '\n', f->ahead.len) || memchr(f->ahead.ptr, '\r', f->ahead.len));
}

static bool tt_pipe_load(tt_file *f, bool whole, int64_t most, int line) {
    bool ended = false;
    while (!tt_pipe_enough(f, whole, most)) {
        int64_t n = !ended && tt_pipe_waits(f, whole, most) ? 0 : tt_pipe_whole(f, ended);
        if (n == 0 && ended) break;
        if (n == 0 ? !tt_pipe_more(f, &ended, line) : !tt_pipe_release(f, n, line)) return false;
    }
    if (!f->data) f->data = tt_alloc(1);
    return true;
}

static bool tt_file_ready(tt_file *f, bool whole, int64_t most, int line) {
    if (!tt_file_reading(f, whole ? "read of closed file" : "readline of closed file", line)) return false;
    if (f->kind == TT_FILE_STDIN) return true;
    if (!f->loaded && !f->piped) f->piped = lseek(fileno(f->fp), 0, SEEK_CUR) < 0 && errno == ESPIPE;
    return f->piped ? tt_pipe_load(f, whole, most, line) : tt_file_load(f, line);
}

static int64_t tt_file_span(tt_file *f, int64_t n, int64_t most) {
    if (most < 0 || (f->binary && n < most)) return n;
    if (f->binary) return most;
    int64_t i = 0;
    for (char *at = f->data + f->pos; i < n && most > 0; most--) {
        i++;
        while (i < n && (at[i] & 0xC0) == 0x80) i++;
    }
    return i;
}

static int64_t tt_file_reach(tt_file *f, bool whole, int64_t most) {
    char *at = f->data + f->pos, *end = whole ? NULL : tt_file_line_end(f, f->len - f->pos);
    return tt_file_span(f, end ? end - at + 1 : f->len - f->pos, most);
}

static bool tt_file_ends(const tt_file *f, bool whole, int64_t n) {
    return f->pos + n == f->len && (whole || f->data[f->len - 1] != '\n');
}

static tt_str tt_file_take(tt_file *f, bool whole, int64_t most, int line) {
    bool held = f->loaded && f->pos < f->len;
    if (most < 0) most = -1;
    if (!tt_file_ready(f, whole, most, line)) return tt_no_str();
    if (f->kind == TT_FILE_STDIN) return f->binary ? tt_stdin_bytes(whole, most, line) : tt_stdin_text(whole, most, line);
    int64_t n = tt_file_reach(f, whole, most);
    if (held && tt_file_ends(f, whole, n)) {
        if (!tt_file_grown(f, line)) return tt_no_str();
        n = tt_file_reach(f, whole, most);
    }
    char *at = f->data + f->pos;
    f->pos += n;
    return f->binary ? tt_bytes_new(at, n) : tt_str_new(at, n);
}

static tt_str tt_file_read(tt_file *f, int line) { return tt_file_take(f, true, -1, line); }

static tt_str tt_file_read_some(tt_file *f, int64_t most, int line) {
    if (!f->binary || !f->readable || most >= -1) return tt_file_take(f, true, most, line);
    tt_raise(TT_VALUE_ERROR, "read length must be non-negative or -1", line);
    return tt_no_str();
}

static tt_str tt_file_readline(tt_file *f, int line) { return tt_file_take(f, false, -1, line); }

static tt_str tt_file_readline_some(tt_file *f, int64_t most, int line) { return tt_file_take(f, false, most, line); }

static tt_str tt_file_nextline(tt_file *f, int line) {
    tt_str s = tt_file_take(f, false, -1, line);
    f->iterating = !f->binary && s.len > 0;
    return s;
}

static bool tt_file_seekable(tt_file *f, const char *binary_text, int line) {
    bool usable = tt_file_usable(f, binary_text, line);
    if (!usable || (f->kind == TT_FILE_DISK && ftello(f->fp) >= 0)) return usable;
    const char *why = f->binary ? "File or stream is not seekable." : "underlying stream is not seekable";
    tt_raise(TT_UNSUPPORTED_OPERATION, why, line);
    return false;
}

static int64_t tt_unmarked(int64_t codec) {
    return codec == TT_UTF16_CODEC ? TT_UTF16_LE_CODEC : codec == TT_UTF8_SIG_CODEC ? TT_UTF8_CODEC : codec;
}

static int64_t tt_file_coded_spot(tt_file *f, int line) {
    tt_str rest = tt_str_view(f->data + f->pos, f->len - f->pos);
    tt_bytes left = f->encode(&rest, tt_unmarked(f->codec), TT_STRICT_ERRORS, line);
    int64_t at = lseek(fileno(f->fp), 0, SEEK_CUR) - left.len;
    tt_drop_bytes(&left);
    return at;
}

static int64_t tt_file_tell(tt_file *f, int line) {
    if (!tt_file_seekable(f, "I/O operation on closed file", line)) return 0;
    if (f->iterating) {
        tt_raise(TT_O_S_ERROR, "telling position disabled by next() call", line);
        return 0;
    }
    if (f->both && !f->binary && !tt_update_send(f, line)) return 0;
    if (!f->readable) return ftello(f->fp);
    if (f->plain || f->pos == 0) return f->start + f->pos + (f->both ? (int64_t)f->ahead.len : 0);
    if (f->decode && f->exact) return tt_file_coded_spot(f, line);
    const char *why = "`tell` of a text file that is utf-16, holds `\\r` or is read with `errors` is not supported: "
                      "open it with \"rb\"";
    tt_raise(TT_O_S_ERROR, why, line);
    return 0;
}

static bool tt_file_seek_allowed(tt_file *f, int64_t offset, int64_t whence, int line) {
    char why[80] = {0};
    tt_error error = TT_VALUE_ERROR;
    if (whence < 0 || whence > 2) {
        const char *form = f->binary ? "whence value %lld unsupported" : "invalid whence (%lld, should be 0, 1 or 2)";
        snprintf(why, sizeof why, form, (long long)whence);
    } else if (!f->binary && whence != 0 && offset != 0) {
        error = TT_UNSUPPORTED_OPERATION;
        snprintf(why, sizeof why, "can't do nonzero %s-relative seeks", whence == 1 ? "cur" : "end");
    } else if (!f->binary && offset < 0) {
        snprintf(why, sizeof why, "negative seek position %lld", (long long)offset);
    }
    if (why[0]) tt_raise(error, why, line);
    return !why[0];
}

static void tt_file_move(tt_file *f, int64_t to, int line) {
    int64_t at = to - f->start, size = f->size, changed = f->changed, nanos = f->changed_nanos;
    tt_file_look(f);
    bool same = size == f->size && changed == f->changed && nanos == f->changed_nanos;
    bool held = same && !f->both && f->loaded && f->plain && at >= 0 && at < f->len;
    if (held && (f->binary || (f->data[at] & 0xC0) != 0x80)) {
        f->pos = at;
        return;
    }
    if (lseek(fileno(f->fp), (off_t)to, SEEK_SET) < 0) {
        tt_raise_os(errno, NULL, line);
        return;
    }
    tt_file_forget(f, to);
}

static void tt_file_move_writer(tt_file *f, int64_t to, int line) {
    if (f->append && to != f->size) {
        tt_raise(TT_O_S_ERROR, "a file opened to append writes at its end, so it cannot `seek` elsewhere", line);
    } else if (fseeko(f->fp, (off_t)to, SEEK_SET) != 0) {
        tt_raise_os(errno, NULL, line);
    }
}

static bool tt_file_emptied(tt_file *f, int line) {
    if (f->both) return tt_update_send(f, line);
    if (!f->writable || TT_WAITED(fflush(f->fp)) == 0) return true;
    tt_raise_os(errno, NULL, line);
    return false;
}

static int64_t tt_file_seek(tt_file *f, int64_t offset, int64_t whence, int line) {
    if (!tt_file_seekable(f, "seek of closed file", line)) return 0;
    if (!tt_file_seek_allowed(f, offset, whence, line)) return 0;
    if (!tt_file_emptied(f, line)) return 0;
    int64_t from = whence == 1 ? tt_file_tell(f, line) : 0, to = 0;
    if (tt_unwinding) return 0;
    if (whence == 2 || f->append) {
        struct stat now = {0};
        fstat(fileno(f->fp), &now);
        if (whence == 2) from = now.st_size;
        if (f->append) f->size = now.st_size;
    }
    if (__builtin_add_overflow(from, offset, &to) || to < 0) {
        tt_raise_os(EINVAL, NULL, line);
        return 0;
    }
    f->iterating = false;
    f->headed = to != 0;
    if (f->readable) tt_file_move(f, to, line);
    else tt_file_move_writer(f, to, line);
    return to;
}

static int64_t tt_update_truncate(tt_file *f, bool here, int64_t size, int line) {
    if (!tt_update_send(f, line)) return 0;
    int64_t at = here || f->binary ? tt_update_spot(f, line) : 0, to = here ? at : size;
    if (at < 0) return 0;
    if (TT_WAITED(ftruncate(fileno(f->fp), (off_t)to)) != 0) {
        tt_raise_os(errno, NULL, line);
        return 0;
    }
    return !f->binary || tt_update_turn(f, line) ? to : 0;
}

static int64_t tt_file_truncate(tt_file *f, bool here, int64_t size, int line) {
    if (!tt_file_usable(f, "truncate of closed file", line)) return 0;
    if (f->kind != TT_FILE_DISK || !f->writable) {
        tt_raise(TT_UNSUPPORTED_OPERATION, "truncate", line);
        return 0;
    }
    if (f->both) return tt_update_truncate(f, here, size, line);
    int64_t to = here ? ftello(f->fp) : size;
    if ((here && to < 0) || TT_WAITED(fflush(f->fp)) != 0 || TT_WAITED(ftruncate(fileno(f->fp), (off_t)to)) != 0) {
        tt_raise_os(errno, NULL, line);
        return 0;
    }
    return to;
}

static int64_t tt_file_descriptor(tt_file *f, int line) {
    if (!tt_file_queried(f, line)) return -1;
    return f->kind == TT_FILE_DISK ? fileno(f->fp) : f->kind - TT_FILE_STDIN;
}

static bool tt_file_terminal(tt_file *f, int line) {
    int64_t fd = tt_file_descriptor(f, line);
    return fd >= 0 && isatty((int)fd);
}

static void tt_file_enter(tt_file *f, int line) {
    (void)tt_file_open_yet(f, "I/O operation on closed file.", line);
}

static bool tt_file_reads(tt_file *f, int line) {
    return f->readable && tt_file_queried(f, line);
}

static bool tt_file_writes(tt_file *f, int line) {
    return f->writable && tt_file_queried(f, line);
}

static bool tt_file_seeks(tt_file *f, int line) {
    int fd = (int)tt_file_descriptor(f, line);
    return fd >= 0 && lseek(fd, 0, SEEK_CUR) >= 0;
}

static tt_str tt_file_name(tt_file *f) {
    if (f->kind == TT_FILE_DISK) return tt_copy_str(&f->name);
    const char *name = f->kind == TT_FILE_STDIN ? "<stdin>" : f->kind == TT_FILE_STDOUT ? "<stdout>" : "<stderr>";
    return tt_fixed_str(name);
}

static bool tt_file_give(tt_file *f, tt_bytes *sent, int line) {
    size_t len = (size_t)sent->len;
    if (!f->both && !f->stalls && len < TT_FILE_CHUNK) return len == 0 || fwrite(sent->ptr, 1, len, f->fp) == len;
    if (!f->both) return TT_WAITED(fwrite(sent->ptr, 1, len, f->fp)) == len;
    tt_text_put(&f->ahead, sent->ptr, (size_t)sent->len);
    f->headed = true;
    return f->ahead.len < TT_FILE_CHUNK || tt_update_send(f, line);
}

static bool tt_file_put(tt_file *f, tt_str *s, int line) {
    if (f->both && !tt_update_turn(f, line)) return false;
    if (!f->encode) return tt_file_give(f, s, line);
    int64_t codec = f->codec, unmarked = tt_unmarked(codec);
    if (codec != unmarked && (f->both ? f->headed : ftello(f->fp) > 0)) codec = unmarked;
    tt_bytes sent = f->encode(s, codec, f->errors, line);
    bool put = tt_unwinding || tt_file_give(f, &sent, line);
    tt_drop_bytes(&sent);
    return put;
}

static bool tt_file_late(tt_file *f, int line) {
    if (f->kind != TT_FILE_DISK || !f->late.at) return true;
    tt_str said = tt_sink_taken(&f->late, line);
    if (!tt_unwinding && said.len && !tt_file_put(f, &said, line)) tt_raise_os(errno, NULL, line);
    tt_drop_str(&said);
    return !tt_unwinding;
}

static bool tt_file_out(tt_file *f, const char *method, int line) {
    return f->prints || !tt_out_has || tt_out_into || tt_out_has(method, line);
}

static bool tt_file_writing(tt_file *f, const char *binary_text, int line) {
    return tt_file_usable(f, binary_text, line) && tt_file_lets(f->writable, "not writable", line);
}

static tt_printed tt_sink_file(tt_file *f, int line) {
    if (!tt_file_writing(f, "write to closed file", line)) return (tt_printed){0};
    if (f->kind == TT_FILE_STDERR && !f->late.at) tt_sink_stderr(&f->late);
    if (f->kind != TT_FILE_STDOUT) return tt_sink_enter(&f->late, line);
    tt_printed was = tt_sink_was(line);
#ifndef TT_MODULE
    tt_sink_to(f->late.at);
#endif
    return was;
}

static int64_t tt_file_write(tt_file *f, tt_str *s, int line) {
    if (!tt_file_writing(f, "write to closed file", line)) return 0;
    if (f->kind == TT_FILE_STDOUT) {
        if (!tt_file_out(f, "write", line)) return 0;
        tt_sink *around = tt_out_now;
        if (f->apart) tt_out_now = f->late.at;
        tt_out_put(s->ptr, (size_t)s->len);
        tt_out_now = around;
        tt_out_printed();
    } else if (f->kind == TT_FILE_STDERR) {
        tt_write_error(s->ptr, (size_t)s->len);
    } else if (!tt_file_put(f, s, line)) {
        tt_raise_os(errno, NULL, line);
        return 0;
    }
    return f->binary ? s->len : s->chars;
}

static void tt_file_close(tt_file *f, int line) {
    if (f->closed || f->kind == TT_FILE_NONE) return;
    if (f->kind == TT_FILE_DISK) {
        (void)tt_file_late(f, line);
        tt_sink_shut(&f->late, line);
    }
    int why = f->both ? tt_file_sent(f) : 0;
    f->closed = true;
    FILE *fp = f->kind == TT_FILE_DISK ? f->fp : NULL;
    f->fp = NULL;
    tt_free(f->data);
    tt_free(f->ahead.ptr);
    f->data = NULL;
    f->ahead = (tt_text){0};
    if (fp && TT_WAITED(fclose(fp)) != 0 && !why) why = errno;
    if (why && !tt_unwinding) tt_raise_os(why, NULL, line);
}

static void tt_file_flush(tt_file *f, int line) {
    if (!tt_file_usable(f, "flush of closed file", line)) return;
    f->iterating = false;
    if (f->kind == TT_FILE_STDOUT && tt_file_out(f, "flush", line)) tt_out_drain();
    else if (f->kind == TT_FILE_DISK) tt_file_emptied(f, line);
}

static tt_str tt_input(tt_str *prompt, int line) {
    tt_out_put(prompt->ptr, (size_t)prompt->len);
    tt_out_drain();
    tt_str s = tt_stdin_text(false, -1, line);
    if (tt_unwinding) return s;
    if (s.len == 0) {
        tt_raise(TT_E_O_F_ERROR, "EOF when reading a line", line);
        return tt_no_str();
    }
    if (s.ptr[s.len - 1] == '\n') {
        s.len--;
        s.chars--;
    }
    return s;
}
