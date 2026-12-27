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
#include <sys/attr.h>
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

static bool tt_fs_dots(const char *name) { return !strcmp(name, ".") || !strcmp(name, ".."); }

static struct dirent *tt_fs_next(DIR *d) {
    struct dirent *entry;
    do errno = 0;
    while ((entry = TT_WAITED(readdir(d))) && tt_fs_dots(entry->d_name));
    return entry;
}

static void tt_fs_check(int r, int err, tt_str *path, int line) {
    if (r != 0) tt_raise_os(err, path, line);
}

static tt_str tt_fs_raw(tt_str *s, int line) { return tt_str_known(s->ptr, s->len, s->chars); }

static int tt_fs_look(const char *c, bool follow, struct stat *st) { return follow ? TT_WAITED(stat(c, st)) : TT_WAITED(lstat(c, st)); }

static int64_t tt_fs_kind(tt_str *path, bool follow, int line) {
    if (memchr(path->ptr, 0, (size_t)path->len)) return 0;
    char *c = tt_path_cstr(path, line);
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

static TT_THREAD int64_t tt_fs_stat_parts[15];

static void tt_fs_stat(tt_str *path, bool follow, int line) {
    char *c = tt_path_of(path, follow ? "stat" : "lstat", line);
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
    char *c = tt_path_of(path, "stat", line);
    if (!c) return 0;
    struct stat st;
    int r = TT_WAITED(stat(c, &st));
    int err = errno;
    tt_free(c);
    if (r != 0) {
        tt_raise_os(err, path, line);
        return 0;
    }
    return (int64_t)st.st_size;
}

static bool tt_fs_same(tt_str *a, tt_str *b, int line) {
    char *x = tt_path_of(a, "stat", line);
    char *y = x ? tt_path_of(b, "stat", line) : NULL;
    struct stat sa, sb;
    bool same = x && y && TT_WAITED(stat(x, &sa)) == 0 && TT_WAITED(stat(y, &sb)) == 0 && sa.st_dev == sb.st_dev && sa.st_ino == sb.st_ino;
    tt_free(x);
    tt_free(y);
    return same;
}

static bool tt_fs_access(tt_str *path, int mode, int line) {
    char *c = tt_path_of(path, "access", line);
    if (!c) return false;
    bool ok = TT_WAITED(access(c, mode)) == 0;
    tt_free(c);
    return ok;
}

static tt_str tt_fs_getcwd(int line) {
    char buf[4096];
    if (!getcwd(buf, sizeof buf)) {
        tt_raise_os(errno, NULL, line);
        return tt_no_str();
    }
    return tt_outside_cstr(buf, line);
}

static int64_t tt_fs_env_count(int line) {
    (void)line;
    char **held = TT_PROC_ENVIRON;
    int64_t n = 0;
    while (held && held[n]) n++;
    return n;
}

static tt_str tt_fs_env_entry(int64_t at, int line) {
    const char *held = TT_PROC_ENVIRON[at];
    return tt_outside_cstr(held, line);
}

static tt_str tt_fs_env(tt_str *name, int line) {
    char *c = tt_path_cstr(name, line);
    if (!c) return tt_no_str();
    const char *v = getenv(c);
    tt_free(c);
    return v ? tt_outside_cstr(v, line) : tt_no_str();
}

static void tt_fs_warn(tt_str *text, int line) {
    (void)line;
    tt_err_line(*text);
}

static void tt_fs_setenv(tt_str *name, tt_str *value, int line) {
    if (memchr(name->ptr, '=', (size_t)name->len)) {
        tt_raise(TT_VALUE_ERROR, "illegal environment variable name", line);
        return;
    }
    char *key = tt_path_cstr(name, line);
    char *held = key ? tt_path_cstr(value, line) : NULL;
    tt_outside_hold(true);
    int failed = held && setenv(key, held, 1) ? errno : 0;
    tt_outside_hold(false);
    if (failed) tt_raise_os(failed, NULL, line);
    tt_free(key);
    tt_free(held);
}

static void tt_fs_unsetenv(tt_str *name, int line) {
    char *key = tt_path_cstr(name, line);
    tt_outside_hold(true);
    int gone = key && unsetenv(key) ? errno : 0;
    tt_outside_hold(false);
    if (gone) tt_raise_os(gone, NULL, line);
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
        char *name = tt_path_cstr(&(tt_str){.ptr = text->ptr + 1, .len = i - 1}, line);
        if (name == NULL) return tt_no_str();
        struct passwd *pw = getpwnam(name);
        tt_free(name);
        home = pw ? pw->pw_dir : NULL;
    }
    if (!home) return tt_copy_str(text);
    size_t n = strlen(home);
    while (n > 0 && home[n - 1] == '/') n--;
    tt_text out = {0};
    tt_text_put(&out, home, n);
    tt_text_put(&out, text->ptr + i, (size_t)(text->len - i));
    if (out.len == 0) tt_text_put(&out, "/", 1);
    return tt_outside_text(&out, line);
}

static tt_str tt_fs_readlink(tt_str *path, int line) {
    char *c = tt_path_of(path, "readlink", line);
    if (!c) return tt_no_str();
    char buf[4096];
    ssize_t n = TT_WAITED(readlink(c, buf, sizeof buf));
    int err = errno;
    tt_free(c);
    if (n < 0) {
        tt_raise_os(err, path, line);
        return tt_no_str();
    }
    return tt_outside_str(buf, (int64_t)n, line);
}

static void tt_fs_mkdir(tt_str *path, int mode, int line) {
    char *c = tt_path_of(path, "mkdir", line);
    if (!c) return;
    int r = TT_WAITED(mkdir(c, mode));
    int err = errno;
    tt_free(c);
    tt_fs_check(r, err, path, line);
}

static void tt_fs_rmdir(tt_str *path, int line) {
    char *c = tt_path_of(path, "rmdir", line);
    if (!c) return;
    int r = TT_WAITED(rmdir(c));
    int err = errno;
    tt_free(c);
    tt_fs_check(r, err, path, line);
}

static void tt_fs_unlink(tt_str *path, int line) {
    char *c = tt_path_of(path, "unlink", line);
    if (!c) return;
    int r = TT_WAITED(unlink(c));
    int err = errno;
    tt_free(c);
    tt_fs_check(r, err, path, line);
}

static void tt_fs_mode(tt_str *path, int mode, int flags, int line) {
    char *c = tt_path_of(path, "chmod", line);
    if (!c) return;
    int r = TT_WAITED(fchmodat(AT_FDCWD, c, mode, flags));
    int err = errno;
    tt_free(c);
    tt_fs_check(r, err, path, line);
}

static void tt_fs_chmod(tt_str *path, int mode, int line) { tt_fs_mode(path, mode, 0, line); }

static void tt_fs_lchmod(tt_str *path, int mode, int line) { tt_fs_mode(path, mode, AT_SYMLINK_NOFOLLOW, line); }

static void tt_fs_chown(tt_str *path, uid_t user, gid_t group, int line) {
    char *c = tt_path_of(path, "chown", line);
    if (!c) return;
    int failed = TT_WAITED(chown(c, user, group));
    int why = errno;
    tt_free(c);
    tt_fs_check(failed, why, path, line);
}

static int64_t tt_fs_terminal(int fd, int line) {
    struct winsize size;
    if (ioctl(fd, TIOCGWINSZ, &size) == 0) return (int64_t)size.ws_col * 65536 + size.ws_row;
    tt_raise_os(errno, NULL, line);
    return 0;
}

static void tt_fs_paired(const char *name, int (*call)(const char *, const char *), tt_str *from, tt_str *to, int line) {
    char *a = tt_call_cstr(from, name, "src", line);
    char *b = a ? tt_call_cstr(to, name, "dst", line) : NULL;
    if (a && b) {
        int r = TT_WAITED(call(a, b));
        int err = errno;
        if (r != 0) tt_raise_os_paths(err, from, to, line);
    }
    tt_free(a);
    tt_free(b);
}

static void tt_fs_rename(tt_str *from, tt_str *to, int line) { tt_fs_paired("rename", rename, from, to, line); }

static void tt_fs_replace(tt_str *from, tt_str *to, int line) { tt_fs_paired("replace", rename, from, to, line); }

static void tt_fs_symlink(tt_str *target, tt_str *name, int line) { tt_fs_paired("symlink", symlink, target, name, line); }

static void tt_fs_link(tt_str *target, tt_str *name, int line) { tt_fs_paired("link", link, target, name, line); }

static tt_str tt_fs_account(uint32_t id, bool group, int line) {
    struct group *held = group ? getgrgid(id) : NULL;
    struct passwd *owner = group ? NULL : getpwuid(id);
    const char *name = held ? held->gr_name : owner ? owner->pw_name : "";
    return tt_outside_cstr(name, line);
}

static int64_t tt_fs_account_id(tt_str *name, bool group, int line) {
    char *c = tt_path_cstr(name, line);
    if (!c) return -1;
    struct group *held = group ? getgrnam(c) : NULL;
    struct passwd *owner = group ? NULL : getpwnam(c);
    tt_free(c);
    return held ? (int64_t)held->gr_gid : owner ? (int64_t)owner->pw_uid : -1;
}

static void tt_fs_space(tt_str *path, int line) {
    char *c = tt_path_of(path, "statvfs", line);
    if (!c) return;
    struct statvfs disk = {0};
    int r = TT_WAITED(statvfs(c, &disk));
    int err = errno;
    tt_free(c);
    tt_fs_check(r, err, path, line);
    int64_t unit = (int64_t)disk.f_frsize;
    tt_fs_stat_parts[0] = (int64_t)disk.f_blocks * unit;
    tt_fs_stat_parts[1] = (int64_t)(disk.f_blocks - disk.f_bfree) * unit;
    tt_fs_stat_parts[2] = (int64_t)disk.f_bavail * unit;
}

static void tt_fs_chdir(tt_str *path, int line) {
    char *c = tt_path_of(path, "chdir", line);
    if (!c) return;
    int r = TT_WAITED(chdir(c));
    int err = errno;
    tt_free(c);
    tt_fs_check(r, err, path, line);
}

static void tt_fs_truncate(tt_str *path, int64_t length, int line) {
    char *c = tt_path_of(path, "truncate", line);
    if (!c) return;
    int r = TT_WAITED(truncate(c, (off_t)length));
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
    char *c = tt_unwinding ? NULL : tt_path_of(path, "utime", line);
    if (!c) return;
    int r = TT_WAITED(utimensat(AT_FDCWD, c, given ? times : NULL, 0));
    int err = errno;
    tt_free(c);
    tt_fs_check(r, err, TT_PYTHON < 313 ? NULL : path, line);
}

static int64_t tt_fs_known(int64_t result, int line) {
    if (result < 0) tt_raise_os(errno, NULL, line);
    return result;
}

static void tt_fs_fsync(int fd, int line) {
    if (fd >= 0) tt_fs_known(TT_WAITED(fsync(fd)), line);
    else tt_raise_said(TT_VALUE_ERROR, line, "file descriptor cannot be a negative integer (%d)", fd);
}

static int64_t tt_fs_dup2(int fd, int to, bool inheritable, int line) {
    int made = dup2(fd, to);
    if (made >= 0 && !inheritable && fcntl(made, F_SETFD, FD_CLOEXEC) < 0) made = -1;
    return tt_fs_known(made, line);
}

static int64_t tt_fs_open(tt_str *path, int flags, int mode, int line) {
    char *c = tt_path_of(path, "open", line);
    if (!c) return -1;
    int fd = TT_WAITED(open(c, flags | O_CLOEXEC, mode));
    int err = errno;
    tt_free(c);
    tt_fs_check(fd < 0, err, path, line);
    return fd;
}

static tt_bytes tt_fs_read(int fd, int64_t n, int line) {
    if (n < 0) {
        tt_raise_os(EINVAL, NULL, line);
        return tt_no_str();
    }
    n = (int64_t)tt_io_most(n);
    tt_bytes held = tt_str_try(n, n, line);
    if (tt_unwinding) return held;
    ssize_t got;
    do got = TT_WAITED(read(fd, held.ptr, tt_io_most(n)));
    while (got < 0 && errno == EINTR && !tt_interrupted(line));
    int err = errno;
    tt_bytes out = got < 0 ? tt_no_str() : tt_bytes_new(held.ptr, got);
    tt_drop_bytes(&held);
    if (got < 0) tt_raise_os(err, NULL, line);
    return out;
}

static int64_t tt_fs_write(int fd, tt_bytes *data, int line) {
    ssize_t put;
    do put = TT_WAITED(write(fd, data->ptr, tt_io_most(data->len)));
    while (put < 0 && errno == EINTR && !tt_interrupted(line));
    return tt_fs_known(put, line);
}

static void tt_fs_touch(tt_str *path, bool exist_ok, int mode, int line) {
    char *c = tt_path_of(path, exist_ok ? "utime" : "open", line);
    if (!c) return;
    if (exist_ok && TT_WAITED(utimensat(AT_FDCWD, c, NULL, 0)) == 0) {
        tt_free(c);
        return;
    }
    int fd = TT_WAITED(open(c, O_CREAT | O_WRONLY | O_CLOEXEC | (exist_ok ? 0 : O_EXCL), mode));
    int err = errno;
    tt_free(c);
    if (fd < 0) {
        tt_raise_os(err, path, line);
        return;
    }
    TT_WAITED(close(fd));
}

typedef struct {
    char **names;
    unsigned char *kinds;
    int64_t count, cap;
} tt_fs_list;

static TT_THREAD tt_fs_list tt_fs_scanned;

static void tt_fs_list_free(tt_fs_list *list) {
    for (int64_t i = 0; i < list->count; i++) tt_free(list->names[i]);
    tt_free(list->names);
    tt_free(list->kinds);
    *list = (tt_fs_list){0};
}

static unsigned char tt_fs_kind_read(const struct dirent *entry) {
    switch (entry->d_type) {
    case DT_UNKNOWN: return 0;
    case DT_REG: return 1;
    case DT_DIR: return 2;
    case DT_LNK: return 3;
    default: return 4;
    }
}

static int tt_fs_list_read(tt_fs_list *list, const char *path) {
    DIR *d = TT_WAITED(opendir(path));
    if (!d) return errno;
    struct dirent *entry;
    while ((entry = tt_fs_next(d))) {
        if (list->count == list->cap) {
            list->cap = tt_grown(list->cap, list->count + 1, 16);
            list->names = tt_realloc(list->names, (size_t)tt_size(0, list->cap, (int64_t)sizeof(char *)));
            list->kinds = tt_realloc(list->kinds, (size_t)list->cap);
        }
        size_t n = strlen(entry->d_name);
        char *copy = tt_alloc((size_t)tt_size((int64_t)n, 1, 1));
        memcpy(copy, entry->d_name, n + 1);
        list->kinds[list->count] = tt_fs_kind_read(entry);
        list->names[list->count++] = copy;
    }
    int err = errno;
    TT_WAITED(closedir(d));
    return err;
}

static void tt_fs_scan_free(int line) { tt_fs_list_free(&tt_fs_scanned); }

static int64_t tt_fs_scan_as(tt_str *path, const char *call, int line) {
    tt_fs_scan_free(line);
    char *c = tt_path_of(path, call, line);
    if (!c) return 0;
    int err = tt_fs_list_read(&tt_fs_scanned, c);
    tt_free(c);
    if (err) tt_fs_scan_free(line);
    if (err) tt_raise_os(err, path, line);
    return tt_fs_scanned.count;
}

static int64_t tt_fs_scan(tt_str *path, int line) { return tt_fs_scan_as(path, "scandir", line); }

static tt_str tt_fs_scan_name(int64_t i, int line) {
    const char *name = tt_fs_scanned.names[i];
    return tt_outside_cstr(name, line);
}

static int64_t tt_fs_scan_kind(int64_t i, int line) { return tt_fs_scanned.kinds[i]; }

static int tt_fs_open_file(tt_str *path, int flags, mode_t mode, int line) {
    char *c = tt_path_cstr(path, line);
    if (!c) return -1;
    int fd = TT_WAITED(open(c, flags, mode));
    int err = errno;
    tt_free(c);
    if (fd >= 0 && (flags & O_ACCMODE) == O_RDONLY) {
        struct stat st;
        if (fstat(fd, &st) == 0 && S_ISDIR(st.st_mode)) {
            TT_WAITED(close(fd));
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
    while ((n = TT_WAITED(read(fd, buf, sizeof buf))) > 0 || (n < 0 && errno == EINTR && !tt_interrupted(line)))
        if (n > 0) tt_text_put(&t, buf, (size_t)n);
    int err = errno;
    TT_WAITED(close(fd));
    if (n < 0) {
        tt_free(t.ptr);
        tt_raise_os(err, path, line);
        return tt_no_str();
    }
    tt_bytes out = tt_bytes_new(t.ptr, (int64_t)t.len);
    tt_free(t.ptr);
    return out;
}

static bool tt_fs_write_all(int fd, const char *p, int64_t n, int line) {
    while (n > 0) {
        ssize_t w = TT_WAITED(write(fd, p, tt_io_most(n)));
        if (w < 0 && errno == EINTR && !tt_interrupted(line)) continue;
        if (w < 0) return false;
        p += w;
        n -= w;
    }
    return true;
}

static int64_t tt_fs_write_bytes(tt_str *path, tt_bytes *data, int line) {
    int fd = tt_fs_open_file(path, O_WRONLY | O_CREAT | O_TRUNC, 0666, line);
    if (fd < 0) return 0;
    bool ok = tt_fs_write_all(fd, data->ptr, data->len, line);
    int err = errno;
    if (TT_WAITED(close(fd)) != 0 && ok) {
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

static bool tt_fs_fd_at(int fd, int64_t at, int line) {
    return tt_fs_known(lseek(fd, (off_t)at, SEEK_SET), line) >= 0;
}

static tt_bytes tt_fs_fd_read(int fd, int64_t n, int64_t at, int line) {
    return tt_fs_fd_at(fd, at, line) ? tt_fs_read(fd, n, line) : tt_no_str();
}

static void tt_fs_fd_write(int fd, tt_bytes *data, int64_t at, int line) {
    if (!tt_fs_fd_at(fd, at, line)) return;
    if (!tt_fs_write_all(fd, data->ptr, data->len, line)) tt_raise_os(errno, NULL, line);
}

static int64_t tt_fs_fd_size(int fd, int line) {
    struct stat found = {0};
    tt_fs_known(fstat(fd, &found), line);
    return (int64_t)found.st_size;
}

static void tt_fs_fd_truncate(int fd, int64_t n, int line) { tt_fs_known(TT_WAITED(ftruncate(fd, (off_t)n)), line); }

static void tt_fs_fd_close(int fd, int line) { tt_fs_known(TT_WAITED(close(fd)), line); }

static int tt_fs_note(tt_text *bad, const char *path, int err) {
    bad->len = 0;
    tt_text_put(bad, path, strlen(path));
    return err;
}

static void tt_fs_report(int err, tt_text *bad, int line) {
    tt_str p = tt_outside_text(bad, line);
    if (err) tt_raise_os(err, &p, line);
    tt_drop_str(&p);
}

static int tt_fs_copy_data(const char *from, const char *to, tt_text *bad, int line) {
    struct stat st;
    if (TT_WAITED(stat(from, &st)) == 0 && S_ISDIR(st.st_mode)) return tt_fs_note(bad, from, EISDIR);
    int in = TT_WAITED(open(from, O_RDONLY | O_CLOEXEC));
    if (in < 0) return tt_fs_note(bad, from, errno);
    int out = TT_WAITED(open(to, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0666));
    if (out < 0) {
        int err = errno;
        TT_WAITED(close(in));
        return tt_fs_note(bad, to, err);
    }
    char buf[65536];
    const char *at = from;
    int err = 0;
    ssize_t n;
    while (!err && (n = TT_WAITED(read(in, buf, sizeof buf))) != 0) {
        if (n < 0 && errno == EINTR && !tt_interrupted(line)) continue;
        if (n < 0) err = errno;
        else if (!tt_fs_write_all(out, buf, (int64_t)n, line)) {
            err = errno;
            at = to;
        }
    }
    TT_WAITED(close(in));
    if (TT_WAITED(close(out)) != 0 && !err) {
        err = errno;
        at = to;
    }
    return err ? tt_fs_note(bad, at, err) : 0;
}

static int tt_fs_copy_status(const char *from, const char *to, bool follow, bool timed, tt_text *bad) {
    struct stat st;
    if (tt_fs_look(from, follow, &st) != 0) return tt_fs_note(bad, from, errno);
    struct timespec times[2] = {{st.st_atime, TT_FS_NANOS(st, atim)}, {st.st_mtime, TT_FS_NANOS(st, mtim)}};
    int flags = follow ? 0 : AT_SYMLINK_NOFOLLOW;
    if (timed && TT_WAITED(utimensat(AT_FDCWD, to, times, flags)) != 0) return tt_fs_note(bad, to, errno);
    if (!follow && !TT_FS_LINK_MODES) return 0;
    return TT_WAITED(fchmodat(AT_FDCWD, to, st.st_mode & 07777, flags)) == 0 ? 0 : tt_fs_note(bad, to, errno);
}

typedef struct tt_fs_spot {
    const struct tt_fs_spot *up;
    const char *name;
} tt_fs_spot;

typedef struct {
    bool ignore, whole, skips, mend, leaf;
    tt_text bad;
} tt_fs_removal;

static int tt_fs_remove_at(int dir, const tt_fs_spot *at, tt_fs_removal *r);

static void tt_fs_spot_put(tt_text *into, const tt_fs_spot *at) {
    if (at->up) tt_fs_spot_put(into, at->up);
    if (at->up && into->ptr[into->len - 1] != '/') tt_text_put(into, "/", 1);
    tt_text_put(into, at->name, strlen(at->name));
}

static int tt_fs_removal_note(tt_fs_removal *r, const tt_fs_spot *at, int err) {
    if (!r->whole) tt_text_put(&r->bad, at->name, strlen(at->name));
    else tt_fs_spot_put(&r->bad, r->leaf && at->up ? at->up : at);
    return err;
}

static int tt_fs_empty(DIR *d, const tt_fs_spot *at, tt_fs_removal *r) {
    tt_text names = {0};
    for (struct dirent *entry = tt_fs_next(d); entry; entry = tt_fs_next(d))
        tt_text_put(&names, entry->d_name, strlen(entry->d_name) + 1);
    int err = errno;
    for (size_t k = 0; k < names.len && !err; k += strlen(names.ptr + k) + 1)
        err = tt_fs_remove_at(dirfd(d), &(tt_fs_spot){at, names.ptr + k}, r);
    tt_free(names.ptr);
    return err;
}

static int tt_fs_remove_once(int dir, const tt_fs_spot *at, tt_fs_removal *r) {
    struct stat st;
    if (TT_WAITED(fstatat(dir, at->name, &st, AT_SYMLINK_NOFOLLOW)) != 0) return errno;
    r->leaf = !S_ISDIR(st.st_mode);
    if (r->leaf) return TT_WAITED(unlinkat(dir, at->name, 0)) == 0 ? 0 : errno;
    int fd = TT_WAITED(openat(dir, at->name, O_RDONLY | O_NONBLOCK | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC));
    DIR *d = fd < 0 ? NULL : fdopendir(fd);
    if (!d) {
        int err = errno;
        if (fd >= 0) TT_WAITED(close(fd));
        return err;
    }
    int err = tt_fs_empty(d, at, r);
    TT_WAITED(closedir(d));
    r->leaf = false;
    return err || TT_WAITED(unlinkat(dir, at->name, AT_REMOVEDIR)) == 0 ? err : errno;
}

static void tt_fs_unlock(int dir, const char *name) {
#ifdef __APPLE__
    uint32_t none = 0;
    struct attrlist flags = {.bitmapcount = ATTR_BIT_MAP_COUNT, .commonattr = ATTR_CMN_FLAGS};
    TT_WAITED(setattrlistat(dir, name, &flags, &none, sizeof none, FSOPT_NOFOLLOW));
#endif
    if (TT_WAITED(fchmodat(dir, name, S_IRWXU, AT_SYMLINK_NOFOLLOW)) != 0) return;
}

static int tt_fs_remove_at(int dir, const tt_fs_spot *at, tt_fs_removal *r) {
    int err = tt_fs_remove_once(dir, at, r);
    if (r->mend && !r->bad.len && (err == EACCES || err == EPERM)) {
        if (at->up) tt_fs_unlock(dir, ".");
        tt_fs_unlock(dir, at->name);
        err = tt_fs_remove_once(dir, at, r);
    }
    if (r->bad.len) return err;
    bool gone = err == ENOENT && (r->mend || (r->skips && at->up));
    return r->ignore || gone || !err ? 0 : tt_fs_removal_note(r, at, err);
}

static void tt_fs_copied(char *a, char *b, int err, tt_text *bad, int line) {
    tt_free(a);
    tt_free(b);
    tt_fs_report(err, bad, line);
}

static void tt_fs_copyfile(tt_str *from, tt_str *to, int line) {
    char *a = tt_path_cstr(from, line), *b = a ? tt_path_cstr(to, line) : NULL;
    tt_text bad = {0};
    int err = b ? tt_fs_copy_data(a, b, &bad, line) : 0;
    tt_fs_copied(a, b, err, &bad, line);
}

static void tt_fs_copystat(tt_str *from, tt_str *to, bool follow, bool timed, int line) {
    char *a = tt_path_of(from, "stat", line);
    char *b = a ? tt_path_of(to, timed ? "utime" : "chmod", line) : NULL;
    tt_text bad = {0};
    int err = b ? tt_fs_copy_status(a, b, follow, timed, &bad) : 0;
    tt_fs_copied(a, b, err, &bad, line);
}

static int tt_fs_no_tree(const char *c, bool *link) {
    struct stat st;
    if (TT_WAITED(lstat(c, &st)) != 0) return errno;
    if (S_ISDIR(st.st_mode)) return 0;
    int fd = TT_WAITED(open(c, O_RDONLY | O_NONBLOCK | O_CLOEXEC));
    if (fd < 0) return errno;
    TT_WAITED(close(fd));
    *link = S_ISLNK(st.st_mode);
    return ENOTDIR;
}

static void tt_fs_rmtree(tt_str *path, bool ignore, bool whole, bool skips, bool mend, int line) {
    char *c = ignore && !whole ? tt_known_cstr(path) : tt_path_of(path, "lstat", line);
    if (!c) return;
    bool link = false;
    tt_fs_removal r = {.ignore = ignore, .whole = whole, .skips = skips, .mend = mend};
    int err = tt_fs_no_tree(c, &link);
    if (!err) err = tt_fs_remove_at(AT_FDCWD, &(tt_fs_spot){NULL, c}, &r);
    else if (link && !ignore) tt_raise(TT_O_S_ERROR, "Cannot call rmtree on a symbolic link", line);
    else if (!ignore) tt_fs_note(&r.bad, c, err);
    tt_free(c);
    if (ignore) err = 0;
    tt_fs_report(tt_unwinding ? 0 : err, &r.bad, line);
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
static TT_THREAD tt_text *tt_fs_redirected[TT_FS_REDIRECTS];
static TT_THREAD int tt_fs_redirects;

static void tt_fs_redirect_begin(int line) {
    if (tt_fs_redirects == TT_FS_REDIRECTS) {
        tt_raise(TT_RECURSION_ERROR, "redirect_stdout is nested too deeply", line);
        return;
    }
    tt_text *into = tt_alloc(sizeof(tt_text));
    *into = (tt_text){0};
    tt_fs_redirected[tt_fs_redirects++] = tt_capture(into);
}

static tt_str tt_fs_redirect_taken(int line) {
    tt_text printed = *tt_out_into;
    *tt_out_into = (tt_text){0};
    return tt_outside_text(&printed, line);
}

static tt_str tt_fs_redirect_end(int line) {
    tt_text *into = tt_out_into;
    tt_out_into = tt_fs_redirected[--tt_fs_redirects];
    tt_str r = tt_outside_text(into, line);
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
    return tt_outside_cstr(parts[field], line);
}

static TT_THREAD struct termios tt_tty_before;
static TT_THREAD struct sigaction tt_tty_old;

static int64_t tt_fs_tty_open(int line) {
    (void)line;
    return TT_WAITED(open("/dev/tty", O_RDWR | O_NOCTTY | O_CLOEXEC));
}

static bool tt_fs_tty_hush(int fd, int line) {
    (void)line;
    if (tcgetattr(fd, &tt_tty_before) != 0) return false;
    struct termios quiet = tt_tty_before;
    quiet.c_lflag &= ~(tcflag_t)ECHO;
    tt_out_flush();
    sigaction(SIGINT, NULL, &tt_tty_old);
    tt_interrupts_on();
    if (TT_WAITED(tcsetattr(fd, TT_TTY_SET, &quiet)) == 0) return true;
    sigaction(SIGINT, &tt_tty_old, NULL);
    return false;
}

static void tt_fs_tty_restore(int fd, int line) {
    int failed = TT_WAITED(tcsetattr(fd, TT_TTY_SET, &tt_tty_before));
    int why = errno;
    sigaction(SIGINT, &tt_tty_old, NULL);
    if (failed) tt_raise_os(why, NULL, line);
    else tt_interrupted(line);
}

static void tt_fs_tty_say(int fd, tt_str *text, int line) {
    int64_t sent = 0;
    while (sent < text->len) {
        ssize_t put = TT_WAITED(write(fd, text->ptr + sent, tt_io_most((text->len - sent))));
        if (put < 0 && errno == EINTR && !tt_interrupted(line)) continue;
        if (put < 0) {
            tt_raise_os(errno, NULL, line);
            return;
        }
        sent += put;
    }
}

static tt_str tt_fs_tty_line(int fd, int line) {
    tt_text typed = {0};
    char key = 0;
    while (key != '\n') {
        ssize_t got = TT_WAITED(read(fd, &key, 1));
        if (got < 0 && errno == EINTR && !tt_interrupted(line)) continue;
        if (got < 0) tt_raise_os(errno, NULL, line);
        if (got <= 0) break;
        tt_text_put(&typed, &key, 1);
    }
    return tt_outside_text(&typed, line);
}

static tt_str tt_fs_username(int line) {
    struct passwd *entry = getpwuid(getuid());
    return entry ? tt_outside_cstr(entry->pw_name, line) : tt_no_str();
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
    char said[64];
    size_t length = confstr(_CS_GNU_LIBC_VERSION, said, sizeof said);
    return length > 0 && length <= sizeof said ? tt_outside_cstr(said, line) : tt_no_str();
}
