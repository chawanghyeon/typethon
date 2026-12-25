#include <dirent.h>
#include <fcntl.h>
#include <grp.h>
#include <pwd.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/types.h>
#include <termios.h>
#include <time.h>
#ifdef TCSASOFT
#define TT_TTY_SET (TCSAFLUSH | TCSASOFT)
#else
#define TT_TTY_SET TCSAFLUSH
#endif
#ifdef __APPLE__
#include <crt_externs.h>
#define TT_PROC_ENVIRON (*_NSGetEnviron())
#define TT_FS_LINK_MODES 1
#define TT_FS_BORN(st) (int64_t)st.st_birthtimespec.tv_sec, (int64_t)st.st_birthtimespec.tv_nsec
#else
extern char **environ;
#define TT_PROC_ENVIRON environ
#define TT_FS_LINK_MODES 0
#define TT_FS_BORN(st) 0, 0
#endif

#ifndef _CS_GNU_LIBC_VERSION
#define _CS_GNU_LIBC_VERSION (-1)
#endif

static const char *const tt_fs_nul = "embedded null byte";

static char *tt_fs_cstr(tt_str *s, int line) {
    if (memchr(s->ptr, 0, (size_t)s->len)) {
        tt_raise(TT_VALUE_ERROR, tt_fs_nul, line);
        return NULL;
    }
    char *c = tt_alloc((size_t)tt_size(s->len, 1, 1));
    if (s->len) memcpy(c, s->ptr, (size_t)s->len);
    c[s->len] = 0;
    return c;
}

static bool tt_fs_dots(const char *name) { return !strcmp(name, ".") || !strcmp(name, ".."); }

static struct dirent *tt_fs_next(DIR *d) {
    struct dirent *entry;
    while ((entry = readdir(d)) && tt_fs_dots(entry->d_name)) {}
    return entry;
}

static struct dirent *tt_fs_more(DIR *d, int err) { return err ? NULL : tt_fs_next(d); }

static char *tt_fs_second(char *first, tt_str *to, int line) { return first ? tt_fs_cstr(to, line) : NULL; }

static void tt_fs_check(int r, int err, tt_str *path, int line) {
    if (r != 0) tt_raise_os(err, path, line);
}

static tt_str tt_fs_raw(tt_str *s, int line) { return tt_str_known(s->ptr, s->len, s->chars); }

static int tt_fs_look(const char *c, bool follow, struct stat *st) { return follow ? stat(c, st) : lstat(c, st); }

static int64_t tt_fs_kind(tt_str *path, bool follow, int line) {
    if (memchr(path->ptr, 0, (size_t)path->len)) return 0;
    char *c = tt_fs_cstr(path, line);
    struct stat st;
    int r = tt_fs_look(c, follow, &st);
    int err = errno;
    tt_free(c);
    if (r != 0) {
        if (err == ENOENT || err == ENOTDIR || err == EBADF || err == ELOOP) return 0;
        tt_raise_os(err, path, line);
        return 0;
    }
    if (S_ISREG(st.st_mode)) return 1;
    if (S_ISDIR(st.st_mode)) return 2;
    if (S_ISLNK(st.st_mode)) return 3;
    return 4;
}

static int64_t tt_fs_stat_parts[15];

static void tt_fs_stat(tt_str *path, bool follow, int line) {
    char *c = tt_fs_cstr(path, line);
    if (!c) return;
    struct stat st;
    int r = tt_fs_look(c, follow, &st);
    int err = errno;
    tt_free(c);
    if (r != 0) {
        tt_raise_os(err, path, line);
        return;
    }
    int64_t parts[] = {(int64_t)st.st_mode,  (int64_t)st.st_ino,        (int64_t)st.st_dev,   (int64_t)st.st_nlink,
                       (int64_t)st.st_uid,   (int64_t)st.st_gid,        (int64_t)st.st_size,  (int64_t)st.st_atime,
                       TT_FS_NANOS(st, atim), (int64_t)st.st_mtime,     TT_FS_NANOS(st, mtim), (int64_t)st.st_ctime,
                       TT_FS_NANOS(st, ctim),   TT_FS_BORN(st)};
    memcpy(tt_fs_stat_parts, parts, sizeof parts);
}

static int64_t tt_fs_stat_part(int64_t which, int line) { return tt_fs_stat_parts[which]; }

static double tt_fs_time(tt_str *path, int64_t which, int line) {
    tt_fs_stat(path, true, line);
    return (double)tt_fs_stat_parts[which] + 1e-9 * (double)tt_fs_stat_parts[which + 1];
}

static bool tt_fs_samefile(tt_str *a, tt_str *b, int line) {
    tt_fs_stat(a, true, line);
    int64_t inode = tt_fs_stat_parts[1], device = tt_fs_stat_parts[2];
    if (tt_unwinding) return false;
    tt_fs_stat(b, true, line);
    return inode == tt_fs_stat_parts[1] && device == tt_fs_stat_parts[2];
}

static int64_t tt_fs_size(tt_str *path, int line) {
    char *c = tt_fs_cstr(path, line);
    if (!c) return 0;
    struct stat st;
    int r = stat(c, &st);
    int err = errno;
    tt_free(c);
    if (r != 0) {
        tt_raise_os(err, path, line);
        return 0;
    }
    return (int64_t)st.st_size;
}

static bool tt_fs_same(tt_str *a, tt_str *b, int line) {
    char *x = tt_fs_cstr(a, line);
    char *y = tt_fs_cstr(b, line);
    struct stat sa, sb;
    bool same = x && y && stat(x, &sa) == 0 && stat(y, &sb) == 0 && sa.st_dev == sb.st_dev && sa.st_ino == sb.st_ino;
    tt_free(x);
    tt_free(y);
    return same;
}

static bool tt_fs_access(tt_str *path, int64_t mode, int line) {
    char *c = tt_fs_cstr(path, line);
    if (!c) return false;
    bool ok = access(c, (int)mode) == 0;
    tt_free(c);
    return ok;
}

static tt_str tt_fs_getcwd(int line) {
    char buf[4096];
    if (!getcwd(buf, sizeof buf)) {
        tt_raise_os(errno, NULL, line);
        return tt_no_str();
    }
    return tt_cstr_str(buf);
}

static int64_t tt_fs_env_count(int line) {
    (void)line;
    char **held = TT_PROC_ENVIRON;
    int64_t n = 0;
    while (held && held[n]) n++;
    return n;
}

static tt_str tt_fs_env_entry(int64_t at, int line) {
    (void)line;
    const char *held = TT_PROC_ENVIRON[at];
    return tt_cstr_str(held);
}

static tt_str tt_fs_env(tt_str *name, int line) {
    char *c = tt_fs_cstr(name, line);
    if (!c) return tt_no_str();
    const char *v = getenv(c);
    tt_free(c);
    return v ? tt_cstr_str(v) : tt_no_str();
}

static void tt_fs_warn(tt_str *text, int line) {
    (void)line;
    fprintf(stderr, "%.*s\n", (int)text->len, text->ptr);
}

static void tt_fs_setenv(tt_str *name, tt_str *value, int line) {
    if (memchr(name->ptr, '=', (size_t)name->len)) {
        tt_raise(TT_VALUE_ERROR, "illegal environment variable name", line);
        return;
    }
    char *key = tt_fs_cstr(name, line);
    char *held = key ? tt_fs_cstr(value, line) : NULL;
    if (held && setenv(key, held, 1)) tt_raise_os(errno, NULL, line);
    tt_free(key);
    tt_free(held);
}

static void tt_fs_unsetenv(tt_str *name, int line) {
    char *key = tt_fs_cstr(name, line);
    if (key && unsetenv(key)) tt_raise_os(errno, NULL, line);
    tt_free(key);
}

static tt_str tt_fs_expanduser(tt_str *text, int line) {
    int64_t i = 1;
    while (i < text->len && text->ptr[i] != '/') i++;
    const char *home = NULL;
    if (i == 1) {
        home = getenv("HOME");
        if (!home) {
            struct passwd *pw = getpwuid(getuid());
            home = pw ? pw->pw_dir : NULL;
        }
    } else {
        char *name = tt_alloc((size_t)tt_size(i, 1, 1));
        memcpy(name, text->ptr + 1, (size_t)i - 1);
        name[i - 1] = 0;
        struct passwd *pw = getpwnam(name);
        tt_free(name);
        home = pw ? pw->pw_dir : NULL;
    }
    if (!home) return tt_str_new(text->ptr, text->len);
    size_t n = strlen(home);
    while (n > 0 && home[n - 1] == '/') n--;
    tt_text out = {0};
    tt_text_put(&out, home, n);
    tt_text_put(&out, text->ptr + i, (size_t)(text->len - i));
    if (out.len == 0) tt_text_put(&out, "/", 1);
    return tt_text_str(&out);
}

static tt_str tt_fs_readlink(tt_str *path, int line) {
    char *c = tt_fs_cstr(path, line);
    if (!c) return tt_no_str();
    char buf[4096];
    ssize_t n = readlink(c, buf, sizeof buf);
    int err = errno;
    tt_free(c);
    if (n < 0) {
        tt_raise_os(err, path, line);
        return tt_no_str();
    }
    return tt_str_new(buf, (int64_t)n);
}

static void tt_fs_mkdir(tt_str *path, int64_t mode, int line) {
    char *c = tt_fs_cstr(path, line);
    if (!c) return;
    int r = mkdir(c, (mode_t)mode);
    int err = errno;
    tt_free(c);
    tt_fs_check(r, err, path, line);
}

static void tt_fs_rmdir(tt_str *path, int line) {
    char *c = tt_fs_cstr(path, line);
    if (!c) return;
    int r = rmdir(c);
    int err = errno;
    tt_free(c);
    tt_fs_check(r, err, path, line);
}

static void tt_fs_unlink(tt_str *path, int line) {
    char *c = tt_fs_cstr(path, line);
    if (!c) return;
    int r = unlink(c);
    int err = errno;
    tt_free(c);
    tt_fs_check(r, err, path, line);
}

static void tt_fs_chmod(tt_str *path, int64_t mode, int line) {
    char *c = tt_fs_cstr(path, line);
    if (!c) return;
    int r = chmod(c, (mode_t)mode);
    int err = errno;
    tt_free(c);
    tt_fs_check(r, err, path, line);
}

static bool tt_fs_id_refused(int64_t id, bool user, int line) {
    if (id >= -1 && id <= (int64_t)UINT32_MAX) return false;
    tt_raise(TT_OVERFLOW_ERROR, user ? "uid is less than minimum" : "gid is less than minimum", line);
    return true;
}

static void tt_fs_chown(tt_str *path, int64_t user, int64_t group, int line) {
    if (tt_fs_id_refused(user, true, line) || tt_fs_id_refused(group, false, line)) return;
    char *c = tt_fs_cstr(path, line);
    if (!c) return;
    int failed = chown(c, (uid_t)user, (gid_t)group);
    int why = errno;
    tt_free(c);
    tt_fs_check(failed, why, path, line);
}

static int64_t tt_fs_terminal(int64_t fd, int line) {
    struct winsize size;
    if (ioctl((int)fd, TIOCGWINSZ, &size) == 0) return (int64_t)size.ws_col * 65536 + size.ws_row;
    tt_raise_os(errno, NULL, line);
    return 0;
}

static void tt_fs_paired(int (*call)(const char *, const char *), tt_str *from, tt_str *to, int line) {
    char *a = tt_fs_cstr(from, line);
    char *b = tt_fs_second(a, to, line);
    if (a && b) {
        int r = call(a, b);
        int err = errno;
        if (r != 0) tt_raise_os_paths(err, from, to, line);
    }
    tt_free(a);
    tt_free(b);
}

static void tt_fs_rename(tt_str *from, tt_str *to, int line) { tt_fs_paired(rename, from, to, line); }

static void tt_fs_symlink(tt_str *target, tt_str *name, int line) { tt_fs_paired(symlink, target, name, line); }

static void tt_fs_link(tt_str *target, tt_str *name, int line) { tt_fs_paired(link, target, name, line); }

static void tt_fs_lchmod(tt_str *path, int64_t mode, int line) {
    char *c = tt_fs_cstr(path, line);
    if (!c) return;
    int r = fchmodat(AT_FDCWD, c, (mode_t)mode, AT_SYMLINK_NOFOLLOW);
    int err = errno;
    tt_free(c);
    tt_fs_check(r, err, path, line);
}

static tt_str tt_fs_account(int64_t id, bool group, int line) {
    (void)line;
    struct group *held = group ? getgrgid((gid_t)id) : NULL;
    struct passwd *owner = group ? NULL : getpwuid((uid_t)id);
    const char *name = held ? held->gr_name : owner ? owner->pw_name : "";
    return tt_cstr_str(name);
}

static int64_t tt_fs_account_id(tt_str *name, bool group, int line) {
    char *c = tt_fs_cstr(name, line);
    if (!c) return -1;
    struct group *held = group ? getgrnam(c) : NULL;
    struct passwd *owner = group ? NULL : getpwnam(c);
    tt_free(c);
    return held ? (int64_t)held->gr_gid : owner ? (int64_t)owner->pw_uid : -1;
}

static void tt_fs_space(tt_str *path, int line) {
    char *c = tt_fs_cstr(path, line);
    if (!c) return;
    struct statvfs disk = {0};
    int r = statvfs(c, &disk);
    int err = errno;
    tt_free(c);
    tt_fs_check(r, err, path, line);
    int64_t unit = (int64_t)disk.f_frsize;
    tt_fs_stat_parts[0] = (int64_t)disk.f_blocks * unit;
    tt_fs_stat_parts[1] = (int64_t)(disk.f_blocks - disk.f_bfree) * unit;
    tt_fs_stat_parts[2] = (int64_t)disk.f_bavail * unit;
}

static void tt_fs_chdir(tt_str *path, int line) {
    char *c = tt_fs_cstr(path, line);
    if (!c) return;
    int r = chdir(c);
    int err = errno;
    tt_free(c);
    tt_fs_check(r, err, path, line);
}

static void tt_fs_truncate(tt_str *path, int64_t length, int line) {
    char *c = tt_fs_cstr(path, line);
    if (!c) return;
    int r = truncate(c, (off_t)length);
    int err = errno;
    tt_free(c);
    tt_fs_check(r, err, path, line);
}

static const char *const tt_fs_no_time = "Invalid value NaN (not a number)";
static const char *const tt_fs_far_time = "timestamp out of range for platform time_t";

static struct timespec tt_fs_instant(double at, int line) {
    double whole = 0, nanos = floor(modf(at, &whole) * 1e9);
    if (nanos < 0) {
        nanos += 1e9;
        whole -= 1;
    }
    if (whole > -9.2e18 && whole < 9.2e18) return (struct timespec){(time_t)whole, (long)nanos};
    if (at != at) tt_raise(TT_VALUE_ERROR, tt_fs_no_time, line);
    else tt_raise(TT_OVERFLOW_ERROR, tt_fs_far_time, line);
    return (struct timespec){0};
}

static void tt_fs_utime(tt_str *path, bool given, double seen, double changed, int line) {
    struct timespec first = tt_fs_instant(given ? seen : 0, line);
    if (tt_unwinding) return;
    struct timespec times[2] = {first, tt_fs_instant(given ? changed : 0, line)};
    char *c = tt_unwinding ? NULL : tt_fs_cstr(path, line);
    if (!c) return;
    int r = utimensat(AT_FDCWD, c, given ? times : NULL, 0);
    int err = errno;
    tt_free(c);
    tt_fs_check(r, err, TT_PYTHON < 313 ? NULL : path, line);
}

static int64_t tt_fs_known(int64_t result, int line) {
    if (result < 0) tt_raise_os(errno, NULL, line);
    return result;
}

static int64_t tt_fs_dup2(int64_t fd, int64_t to, bool inheritable, int line) {
    int made = dup2((int)fd, (int)to);
    if (made >= 0 && !inheritable && fcntl(made, F_SETFD, FD_CLOEXEC) < 0) made = -1;
    return tt_fs_known(made, line);
}

static int64_t tt_fs_open(tt_str *path, int64_t flags, int64_t mode, int line) {
    char *c = tt_fs_cstr(path, line);
    if (!c) return -1;
    int fd = open(c, (int)flags | O_CLOEXEC, (mode_t)mode);
    int err = errno;
    tt_free(c);
    tt_fs_check(fd < 0, err, path, line);
    return fd;
}

static tt_bytes tt_fs_read(int64_t fd, int64_t n, int line) {
    if (n < 0) {
        tt_raise_os(EINVAL, NULL, line);
        return tt_no_str();
    }
    tt_bytes held = tt_str_try(n, n, line);
    if (tt_unwinding) return held;
    ssize_t got;
    do got = read((int)fd, held.ptr, (size_t)n);
    while (got < 0 && errno == EINTR);
    int err = errno;
    tt_bytes out = got < 0 ? tt_no_str() : tt_bytes_new(held.ptr, got);
    tt_drop_bytes(&held);
    if (got < 0) tt_raise_os(err, NULL, line);
    return out;
}

static int64_t tt_fs_write(int64_t fd, tt_bytes *data, int line) {
    ssize_t put;
    do put = write((int)fd, data->ptr, (size_t)data->len);
    while (put < 0 && errno == EINTR);
    return tt_fs_known(put, line);
}

static void tt_fs_touch(tt_str *path, bool exist_ok, int64_t mode, int line) {
    char *c = tt_fs_cstr(path, line);
    if (!c) return;
    if (exist_ok && utimensat(AT_FDCWD, c, NULL, 0) == 0) {
        tt_free(c);
        return;
    }
    int fd = open(c, O_CREAT | O_WRONLY | (exist_ok ? 0 : O_EXCL), (mode_t)mode);
    int err = errno;
    tt_free(c);
    if (fd < 0) {
        tt_raise_os(err, path, line);
        return;
    }
    close(fd);
}

typedef struct {
    char **names;
    int64_t count, cap;
} tt_fs_list;

static tt_fs_list tt_fs_scanned;

static void tt_fs_list_free(tt_fs_list *list) {
    for (int64_t i = 0; i < list->count; i++) tt_free(list->names[i]);
    tt_free(list->names);
    *list = (tt_fs_list){0};
}

static int tt_fs_list_read(tt_fs_list *list, const char *path) {
    DIR *d = opendir(path);
    if (!d) return errno;
    struct dirent *entry;
    while ((entry = tt_fs_next(d))) {
        if (list->count == list->cap) {
            list->cap = tt_grown(list->cap, list->count + 1, 16);
            list->names = tt_realloc(list->names, (size_t)tt_size(0, list->cap, (int64_t)sizeof(char *)));
        }
        size_t n = strlen(entry->d_name);
        char *copy = tt_alloc((size_t)tt_size((int64_t)n, 1, 1));
        memcpy(copy, entry->d_name, n + 1);
        list->names[list->count++] = copy;
    }
    closedir(d);
    return 0;
}

static void tt_fs_scan_free(int line) { tt_fs_list_free(&tt_fs_scanned); }

static int64_t tt_fs_scan(tt_str *path, int line) {
    tt_fs_scan_free(line);
    char *c = tt_fs_cstr(path, line);
    if (!c) return 0;
    int err = tt_fs_list_read(&tt_fs_scanned, c);
    tt_free(c);
    if (err) tt_raise_os(err, path, line);
    return tt_fs_scanned.count;
}

static tt_str tt_fs_scan_name(int64_t i, int line) {
    const char *name = tt_fs_scanned.names[i];
    return tt_cstr_str(name);
}

static int tt_fs_open_file(tt_str *path, int flags, mode_t mode, int line) {
    char *c = tt_fs_cstr(path, line);
    if (!c) return -1;
    int fd = open(c, flags, mode);
    int err = errno;
    tt_free(c);
    if (fd >= 0 && (flags & O_ACCMODE) == O_RDONLY) {
        struct stat st;
        if (fstat(fd, &st) == 0 && S_ISDIR(st.st_mode)) {
            close(fd);
            fd = -1;
            err = EISDIR;
        }
    }
    if (fd < 0) tt_raise_os(err, path, line);
    return fd;
}

static tt_bytes tt_fs_read_bytes(tt_str *path, int line) {
    int fd = tt_fs_open_file(path, O_RDONLY, 0, line);
    if (fd < 0) return tt_no_str();
    tt_text t = {0};
    char buf[65536];
    ssize_t n = 0;
    while ((n = read(fd, buf, sizeof buf)) > 0 || (n < 0 && errno == EINTR))
        if (n > 0) tt_text_put(&t, buf, (size_t)n);
    int err = errno;
    close(fd);
    if (n < 0) {
        tt_free(t.ptr);
        tt_raise_os(err, path, line);
        return tt_no_str();
    }
    tt_bytes out = tt_bytes_new(t.ptr, (int64_t)t.len);
    tt_free(t.ptr);
    return out;
}

static bool tt_fs_write_all(int fd, const char *p, int64_t n) {
    while (n > 0) {
        ssize_t w = write(fd, p, (size_t)n);
        if (w < 0 && errno == EINTR) continue;
        if (w < 0) return false;
        p += w;
        n -= w;
    }
    return true;
}

static int64_t tt_fs_write_bytes(tt_str *path, tt_bytes *data, int line) {
    int fd = tt_fs_open_file(path, O_WRONLY | O_CREAT | O_TRUNC, 0666, line);
    if (fd < 0) return 0;
    bool ok = tt_fs_write_all(fd, data->ptr, data->len);
    int err = errno;
    if (close(fd) != 0 && ok) {
        ok = false;
        err = errno;
    }
    if (!ok) {
        tt_raise_os(err, path, line);
        return 0;
    }
    return data->len;
}

static int64_t tt_fs_fd_create(tt_str *path, int line) {
    return tt_fs_open(path, O_RDWR | O_CREAT | O_EXCL | O_NOFOLLOW, 0600, line);
}

static bool tt_fs_fd_at(int64_t fd, int64_t at, int line) {
    return tt_fs_known(lseek((int)fd, (off_t)at, SEEK_SET), line) >= 0;
}

static tt_bytes tt_fs_fd_read(int64_t fd, int64_t n, int64_t at, int line) {
    return tt_fs_fd_at(fd, at, line) ? tt_fs_read(fd, n, line) : tt_no_str();
}

static void tt_fs_fd_write(int64_t fd, tt_bytes *data, int64_t at, int line) {
    if (!tt_fs_fd_at(fd, at, line)) return;
    if (!tt_fs_write_all((int)fd, data->ptr, data->len)) tt_raise_os(errno, NULL, line);
}

static int64_t tt_fs_fd_size(int64_t fd, int line) {
    struct stat found = {0};
    tt_fs_known(fstat((int)fd, &found), line);
    return (int64_t)found.st_size;
}

static void tt_fs_fd_truncate(int64_t fd, int64_t n, int line) { tt_fs_known(ftruncate((int)fd, (off_t)n), line); }

static void tt_fs_fd_close(int64_t fd, int line) { tt_fs_known(close((int)fd), line); }

static int tt_fs_note(char *bad, const char *path, int err) {
    snprintf(bad, 4096, "%s", path);
    return err;
}

static char *tt_fs_join(const char *dir, const char *name) {
    size_t n = strlen(dir) + strlen(name) + 2;
    char *out = tt_alloc(n);
    snprintf(out, n, "%s/%s", dir, name);
    return out;
}

static void tt_fs_report(int err, const char *bad, int line) {
    tt_str p = tt_cstr_str(bad);
    tt_raise_os(err, &p, line);
    tt_drop_str(&p);
}

static int tt_fs_copy_data(const char *from, const char *to, char *bad) {
    struct stat st;
    if (stat(from, &st) == 0 && S_ISDIR(st.st_mode)) return tt_fs_note(bad, from, EISDIR);
    int in = open(from, O_RDONLY);
    if (in < 0) return tt_fs_note(bad, from, errno);
    int out = open(to, O_WRONLY | O_CREAT | O_TRUNC, 0666);
    if (out < 0) {
        int err = errno;
        close(in);
        return tt_fs_note(bad, to, err);
    }
    char buf[65536];
    const char *at = from;
    int err = 0;
    ssize_t n;
    while (!err && (n = read(in, buf, sizeof buf)) != 0) {
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) err = errno;
        else if (!tt_fs_write_all(out, buf, (int64_t)n)) {
            err = errno;
            at = to;
        }
    }
    close(in);
    if (close(out) != 0 && !err) {
        err = errno;
        at = to;
    }
    return err ? tt_fs_note(bad, at, err) : 0;
}

static int tt_fs_copy_status(const char *from, const char *to, bool follow, bool timed, char *bad) {
    struct stat st;
    if (tt_fs_look(from, follow, &st) != 0) return tt_fs_note(bad, from, errno);
    struct timespec times[2] = {{st.st_atime, TT_FS_NANOS(st, atim)}, {st.st_mtime, TT_FS_NANOS(st, mtim)}};
    int flags = follow ? 0 : AT_SYMLINK_NOFOLLOW;
    if (timed && utimensat(AT_FDCWD, to, times, flags) != 0) return tt_fs_note(bad, to, errno);
    if (!follow && !TT_FS_LINK_MODES) return 0;
    return fchmodat(AT_FDCWD, to, st.st_mode & 07777, flags) == 0 ? 0 : tt_fs_note(bad, to, errno);
}

static int tt_fs_remove_tree(const char *path, bool ignore, char *bad) {
    struct stat st;
    if (lstat(path, &st) != 0) return tt_fs_note(bad, path, errno);
    if (!S_ISDIR(st.st_mode)) return unlink(path) == 0 ? 0 : tt_fs_note(bad, path, errno);
    DIR *d = opendir(path);
    if (!d) return tt_fs_note(bad, path, errno);
    int err = 0;
    struct dirent *entry;
    while ((entry = tt_fs_more(d, err))) {
        char *child = tt_fs_join(path, entry->d_name);
        int failed = tt_fs_remove_tree(child, ignore, bad);
        err = ignore ? 0 : failed;
        tt_free(child);
    }
    closedir(d);
    if (err) return err;
    return rmdir(path) == 0 ? 0 : tt_fs_note(bad, path, errno);
}

static void tt_fs_copied(char *a, char *b, int err, const char *bad, int line) {
    tt_free(a);
    tt_free(b);
    if (err) tt_fs_report(err, bad, line);
}

static void tt_fs_copyfile(tt_str *from, tt_str *to, int line) {
    char *a = tt_fs_cstr(from, line), *b = tt_fs_second(a, to, line);
    char bad[4096] = "";
    int err = b ? tt_fs_copy_data(a, b, bad) : 0;
    tt_fs_copied(a, b, err, bad, line);
}

static void tt_fs_copystat(tt_str *from, tt_str *to, bool follow, bool timed, int line) {
    char *a = tt_fs_cstr(from, line);
    char *b = tt_fs_second(a, to, line);
    char bad[4096] = "";
    int err = b ? tt_fs_copy_status(a, b, follow, timed, bad) : 0;
    tt_fs_copied(a, b, err, bad, line);
}

static void tt_fs_rmtree(tt_str *path, bool ignore, int line) {
    char *c = tt_fs_cstr(path, line);
    if (!c) return;
    struct stat st;
    char bad[4096] = "";
    int err = 0;
    if (lstat(c, &st) != 0) err = tt_fs_note(bad, c, errno);
    else if (S_ISLNK(st.st_mode)) {
        if (!ignore) tt_raise(TT_O_S_ERROR, "Cannot call rmtree on a symbolic link", line);
        ignore = true;
    } else err = S_ISDIR(st.st_mode) ? tt_fs_remove_tree(c, ignore, bad) : tt_fs_note(bad, c, ENOTDIR);
    tt_free(c);
    if (err && !ignore) tt_fs_report(err, bad, line);
}

static tt_str tt_fs_random_name(int64_t k, int line) {
    static const char chars[] = "abcdefghijklmnopqrstuvwxyz0123456789_";
    unsigned char raw[64];
    char name[64];
    if (k > 64) k = 64;
    if (!tt_entropy(raw, (size_t)k)) {
        tt_raise(TT_O_S_ERROR, "the system random source failed", line);
        return tt_no_str();
    }
    for (int64_t i = 0; i < k; i++) name[i] = chars[raw[i] % (sizeof chars - 1)];
    return tt_str_new(name, k);
}

#define TT_FS_REDIRECTS 32
static tt_text *tt_fs_redirected[TT_FS_REDIRECTS];
static int tt_fs_redirects;

static void tt_fs_redirect_begin(int line) {
    if (tt_fs_redirects == TT_FS_REDIRECTS) {
        tt_raise(TT_RECURSION_ERROR, "redirect_stdout is nested too deeply", line);
        return;
    }
    tt_text *into = tt_alloc(sizeof(tt_text));
    *into = (tt_text){0};
    tt_fs_redirected[tt_fs_redirects++] = tt_capture(into);
}

static tt_str tt_fs_redirect_end(int line) {
    (void)line;
    tt_text *into = tt_out_into;
    tt_out_into = tt_fs_redirected[--tt_fs_redirects];
    tt_str r = into->len ? tt_text_str(into) : tt_no_str();
    tt_free(into);
    return r;
}

static int64_t tt_fs_float_bits(double x, int64_t size, int line) {
    if (size == 8) {
        int64_t bits;
        memcpy(&bits, &x, sizeof bits);
        return bits;
    }
    float single = (float)x;
    if (isinf(single) && !isinf(x)) {
        tt_raise(TT_OVERFLOW_ERROR, "float too large to pack with f format", line);
        return 0;
    }
    uint32_t word;
    memcpy(&word, &single, sizeof word);
    return (int64_t)word;
}

static double tt_fs_bits_float(int64_t bits, int64_t size, int line) {
    (void)line;
    if (size == 8) {
        double wide;
        memcpy(&wide, &bits, sizeof wide);
        return wide;
    }
    uint32_t word = (uint32_t)bits;
    float single;
    memcpy(&single, &word, sizeof single);
    return (double)single;
}

#include <sys/utsname.h>

static tt_str tt_fs_uname(int64_t field, int line) {
    struct utsname u;
    if (uname(&u) != 0) {
        tt_raise_os(errno, NULL, line);
        return tt_no_str();
    }
    const char *parts[] = {u.sysname, u.nodename, u.release, u.version, u.machine};
    return tt_str_new(parts[field], (int64_t)strlen(parts[field]));
}

static struct termios tt_tty_before;
static struct sigaction tt_tty_old;

static int64_t tt_fs_tty_open(int line) {
    (void)line;
    return open("/dev/tty", O_RDWR | O_NOCTTY | O_CLOEXEC);
}

static bool tt_fs_tty_hush(int64_t fd, int line) {
    (void)line;
    if (tcgetattr((int)fd, &tt_tty_before) != 0) return false;
    struct termios quiet = tt_tty_before;
    quiet.c_lflag &= ~(tcflag_t)ECHO;
    tt_out_flush();
    sigaction(SIGINT, NULL, &tt_tty_old);
    tt_interrupts_on();
    if (tcsetattr((int)fd, TT_TTY_SET, &quiet) == 0) return true;
    sigaction(SIGINT, &tt_tty_old, NULL);
    return false;
}

static void tt_fs_tty_restore(int64_t fd, int line) {
    int failed = tcsetattr((int)fd, TT_TTY_SET, &tt_tty_before);
    int why = errno;
    sigaction(SIGINT, &tt_tty_old, NULL);
    if (failed) tt_raise_os(why, NULL, line);
    else tt_interrupted(line);
}

static void tt_fs_tty_say(int64_t fd, tt_str *text, int line) {
    int64_t sent = 0;
    while (sent < text->len) {
        ssize_t put = write((int)fd, text->ptr + sent, (size_t)(text->len - sent));
        if (put < 0 && errno == EINTR && !tt_interrupted(line)) continue;
        if (put < 0) {
            tt_raise_os(errno, NULL, line);
            return;
        }
        sent += put;
    }
}

static tt_str tt_fs_tty_line(int64_t fd, int line) {
    tt_text typed = {0};
    char key = 0;
    while (key != '\n') {
        ssize_t got = read((int)fd, &key, 1);
        if (got < 0 && errno == EINTR && !tt_interrupted(line)) continue;
        if (got < 0) tt_raise_os(errno, NULL, line);
        if (got <= 0) break;
        tt_text_put(&typed, &key, 1);
    }
    bool some = !tt_unwinding && typed.len > 0;
    if (some && tt_decodes(typed.ptr, (int64_t)typed.len, line)) return tt_text_str(&typed);
    tt_free(typed.ptr);
    return tt_no_str();
}

static tt_str tt_fs_username(int line) {
    (void)line;
    struct passwd *entry = getpwuid(getuid());
    return entry ? tt_cstr_str(entry->pw_name) : tt_no_str();
}

static int64_t tt_fs_clock(int line) {
    (void)line;
    return (int64_t)time(NULL);
}

static int64_t tt_fs_local_part(int64_t secs, int64_t which, int line) {
    time_t at = (time_t)secs;
    struct tm held;
    if (!localtime_r(&at, &held)) {
        tt_raise_os(errno, NULL, line);
        return 0;
    }
    int64_t day[] = {(int64_t)held.tm_year + 1900, held.tm_mon + 1, held.tm_mday};
    int64_t clock[] = {held.tm_hour, held.tm_min, held.tm_sec};
    return which < 3 ? day[which] : clock[which - 3];
}

static tt_str tt_fs_libc(int line) {
    (void)line;
    char said[64];
    size_t length = confstr(_CS_GNU_LIBC_VERSION, said, sizeof said);
    return length > 0 && length <= sizeof said ? tt_cstr_str(said) : tt_no_str();
}
