#include <sys/stat.h>

enum { TT_FILE_NONE, TT_FILE_DISK, TT_FILE_STDIN, TT_FILE_STDOUT, TT_FILE_STDERR };

typedef struct {
    FILE *fp;
    char *data;
    int64_t len, pos;
    int kind;
    bool readable, writable, closed, loaded, raw, binary;
} tt_file;
typedef tt_file tt_bfile;
#define tt_drop_bfile tt_drop_file

static tt_file tt_std_stream(int64_t which) {
    tt_file f = {0};
    f.kind = which == 0 ? TT_FILE_STDIN : which == 1 ? TT_FILE_STDOUT : TT_FILE_STDERR;
    f.fp = which == 0 ? stdin : NULL;
    f.readable = which == 0;
    f.writable = which != 0;
    return f;
}

static void tt_drop_file(tt_file *f) {
    if (f->kind == TT_FILE_DISK && f->fp) fclose(f->fp);
    tt_free(f->data);
    *f = (tt_file){0};
}

static tt_error tt_errno_kind(int e) {
    switch (e) {
    case ENOENT: return TT_FILE_NOT_FOUND_ERROR;
    case EEXIST: return TT_FILE_EXISTS_ERROR;
    case EACCES:
    case EPERM: return TT_PERMISSION_ERROR;
    case EISDIR: return TT_IS_A_DIRECTORY_ERROR;
    case ENOTDIR: return TT_NOT_A_DIRECTORY_ERROR;
    default: return TT_O_S_ERROR;
    }
}

static void tt_path_repr(tt_text *t, tt_str *path) {
    bool has_single = memchr(path->ptr, '\'', (size_t)path->len) != NULL;
    bool has_double = memchr(path->ptr, '"', (size_t)path->len) != NULL;
    char quote = has_single && !has_double ? '"' : '\'';
    tt_text_put(t, &quote, 1);
    for (int64_t i = 0; i < path->len; i++) {
        unsigned char c = (unsigned char)path->ptr[i];
        char spelled[8] = {0};
        if (c == '\\' || c == (unsigned char)quote) snprintf(spelled, sizeof spelled, "\\%c", (char)c);
        else if (c == '\n') snprintf(spelled, sizeof spelled, "\\n");
        else if (c == '\r') snprintf(spelled, sizeof spelled, "\\r");
        else if (c == '\t') snprintf(spelled, sizeof spelled, "\\t");
        else if (c < 32 || c == 127) snprintf(spelled, sizeof spelled, "\\x%02x", c);
        if (spelled[0]) tt_text_put(t, spelled, strlen(spelled));
        else tt_text_put(t, path->ptr + i, 1);
    }
    tt_text_put(t, &quote, 1);
}

static void tt_raise_os(int e, tt_str *path, int line) {
    tt_text t = {0};
    char head[96];
    int n = snprintf(head, sizeof head, "[Errno %d] %s", e, strerror(e));
    tt_text_put(&t, head, (size_t)n);
    if (path) {
        tt_text_put(&t, ": ", 2);
        tt_path_repr(&t, path);
    }
    tt_raise_text(tt_errno_kind(e), &t, t.len, line);
}

static char *tt_cstr(tt_str *s) {
    char *name = tt_alloc((size_t)tt_size(s->len, 1, 1));
    if (s->len) memcpy(name, s->ptr, (size_t)s->len);
    name[s->len] = 0;
    return name;
}

static char *tt_path_cstr(tt_str *path, int line) {
    if (memchr(path->ptr, 0, (size_t)path->len)) {
        tt_raise(TT_VALUE_ERROR, "embedded null byte", line);
        return NULL;
    }
    return tt_cstr(path);
}

static tt_file tt_file_open(tt_str *path, char mode, int line) {
    tt_file f = {0};
    char *name = tt_path_cstr(path, line);
    if (!name) return f;
    bool reading = mode == 'r' || mode == 'R';
    const char *how = reading ? "r" : mode == 'w' ? "w" : mode == 'a' ? "a" : "wx";
    FILE *fp = fopen(name, how);
    int err = errno;
    struct stat info;
    if (fp && fstat(fileno(fp), &info) == 0 && S_ISDIR(info.st_mode)) {
        fclose(fp);
        fp = NULL;
        err = EISDIR;
    }
    tt_free(name);
    if (!fp) {
        tt_raise_os(err, path, line);
        return f;
    }
    f.fp = fp;
    f.kind = TT_FILE_DISK;
    f.readable = reading;
    f.writable = !reading;
    f.raw = mode == 'R';
    return f;
}

static tt_file tt_bfile_open(tt_str *path, char mode, int line) {
    tt_file f = tt_file_open(path, mode, line);
    f.binary = true;
    return f;
}

static bool tt_file_usable(tt_file *f, const char *binary_text, int line) {
    if (!f->closed && f->kind != TT_FILE_NONE) return true;
    tt_raise(TT_VALUE_ERROR, f->binary ? binary_text : "I/O operation on closed file.", line);
    return false;
}

static bool tt_file_reading(tt_file *f, const char *binary_text, int line) {
    if (!tt_file_usable(f, binary_text, line)) return false;
    if (f->readable) return true;
    tt_raise(TT_O_S_ERROR, "not readable", line);
    return false;
}

static bool tt_decodes(char *p, int64_t n, int line) {
    tt_bytes read = {.ptr = p, .len = n};
    int64_t end = 0;
    const char *why = "";
    for (int64_t i = 0; i < n; i = end) {
        if (tt_utf8_step((const unsigned char *)p, n, i, &end, &why)) continue;
        tt_decode_error(&read, TT_UTF8_CODEC, i, end, why, line);
        return false;
    }
    return true;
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

static bool tt_file_load(tt_file *f, int line) {
    if (f->loaded) return true;
    int64_t cap = 0, len = 0;
    char *buf = NULL;
    size_t got = 1;
    while (got) {
        if (len == cap) {
            cap = tt_grown(cap, len + 1, 4096);
            buf = tt_realloc(buf, (size_t)cap);
        }
        got = fread(buf + len, 1, (size_t)(cap - len), f->fp);
        len += (int64_t)got;
    }
    int err = ferror(f->fp) ? errno : 0;
    if (err) tt_raise_os(err, NULL, line);
    if (err || (!f->binary && !tt_decodes(buf, len, line))) {
        tt_free(buf);
        return false;
    }
    f->len = f->raw || f->binary ? len : tt_universal_newlines(buf, len);
    f->data = buf;
    f->loaded = true;
    return true;
}

static int tt_stdin_getc(void) {
    int c = getc(stdin);
    if (c != '\r') return c;
    int next = getc(stdin);
    if (next != '\n' && next != EOF) ungetc(next, stdin);
    return '\n';
}

static tt_str tt_stdin_text(bool whole, int line) {
    tt_text t = {0};
    for (int c = tt_stdin_getc(); c != EOF; c = tt_stdin_getc()) {
        char byte = (char)c;
        tt_text_put(&t, &byte, 1);
        if (byte == '\n' && !whole) break;
    }
    if (tt_decodes(t.ptr, (int64_t)t.len, line)) return tt_text_str(&t);
    tt_free(t.ptr);
    return tt_no_str();
}

static bool tt_file_ready(tt_file *f, const char *binary_text, int line) {
    return tt_file_reading(f, binary_text, line) && (f->kind == TT_FILE_STDIN || tt_file_load(f, line));
}

static tt_str tt_file_take(tt_file *f, bool whole, int line) {
    if (!tt_file_ready(f, whole ? "read of closed file" : "readline of closed file", line)) return tt_no_str();
    if (f->kind == TT_FILE_STDIN) return tt_stdin_text(whole, line);
    char *at = f->data + f->pos, *end = whole ? NULL : memchr(at, '\n', (size_t)(f->len - f->pos));
    int64_t n = end ? end - at + 1 : f->len - f->pos;
    f->pos += n;
    return f->binary ? tt_bytes_new(at, n) : tt_str_new(at, n);
}

static tt_str tt_file_read(tt_file *f, int line) { return tt_file_take(f, true, line); }

static tt_str tt_file_readline(tt_file *f, int line) { return tt_file_take(f, false, line); }

static tt_bytes tt_file_read_some(tt_file *f, int64_t n, int line) {
    if (!tt_file_ready(f, "read of closed file", line)) return tt_no_str();
    int64_t left = f->len - f->pos, k = n < 0 || n > left ? left : n;
    tt_bytes r = tt_bytes_new(f->data + f->pos, k);
    f->pos += k;
    return r;
}

static int64_t tt_file_write(tt_file *f, tt_str *s, int line) {
    if (!tt_file_usable(f, "write to closed file", line)) return 0;
    if (!f->writable) {
        tt_raise(TT_O_S_ERROR, "not writable", line);
        return 0;
    }
    if (f->kind == TT_FILE_STDOUT) {
        tt_out_put(s->ptr, (size_t)s->len);
        tt_out_printed();
    } else if (f->kind == TT_FILE_STDERR) {
        tt_write_error(s->ptr, (size_t)s->len);
    } else if (s->len && fwrite(s->ptr, 1, (size_t)s->len, f->fp) != (size_t)s->len) {
        tt_raise_os(errno, NULL, line);
        return 0;
    }
    return f->binary ? s->len : s->chars;
}

static void tt_file_close(tt_file *f, int line) {
    if (f->closed || f->kind == TT_FILE_NONE) return;
    f->closed = true;
    FILE *fp = f->kind == TT_FILE_DISK ? f->fp : NULL;
    f->fp = NULL;
    tt_free(f->data);
    f->data = NULL;
    if (fp && fclose(fp) != 0) tt_raise_os(errno, NULL, line);
}

static void tt_file_flush(tt_file *f, int line) {
    if (!tt_file_usable(f, "flush of closed file", line)) return;
    if (f->kind == TT_FILE_STDOUT) tt_out_flush();
    else if (f->kind == TT_FILE_DISK && f->writable && fflush(f->fp) != 0) tt_raise_os(errno, NULL, line);
}

static tt_str tt_input(tt_str *prompt, int line) {
    tt_out_put(prompt->ptr, (size_t)prompt->len);
    tt_out_flush();
    tt_str s = tt_stdin_text(false, line);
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
