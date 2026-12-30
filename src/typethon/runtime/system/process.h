#include <poll.h>
#include <signal.h>
#include <sys/wait.h>
#include <time.h>

enum { TT_PROC_INHERIT, TT_PROC_PIPE, TT_PROC_NULL, TT_PROC_MERGE };
enum { TT_PROC_ENV = 1, TT_PROC_CWD = 2, TT_PROC_INPUT = 4, TT_PROC_NULL_IN = 128, TT_PROC_SESSION = 256 };
enum { TT_PROC_SEARCH = 512, TT_PROC_NO_NULL = -2 };

static TT_THREAD tt_text tt_proc_out;
static TT_THREAD tt_text tt_proc_err;
static TT_THREAD int64_t tt_proc_state;
static TT_THREAD int tt_proc_error;
static int tt_proc_left_count;
static int *tt_proc_left_pids;

enum { TT_PROC_LATE = 1, TT_PROC_FAILED = 2 };

typedef struct {
    char **v;
    char *copy;
} tt_proc_list;

typedef struct {
    int in[2], out[2], err[2], report[2];
    int nul;
    bool lent;
} tt_proc_pipes;

typedef struct {
    tt_str *args, *env, *cwd;
    int64_t flags;
    int given[3];
} tt_proc_order;

typedef struct {
    int *fd;
    tt_text *into;
} tt_proc_reader;

static double tt_proc_now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec + (double)t.tv_nsec / 1e9;
}

static tt_proc_list tt_proc_split(tt_str *blob, bool at_least_one) {
    int64_t n = blob->len > 0 || at_least_one ? 1 : 0;
    for (int64_t i = 0; i < blob->len; i++) n += blob->ptr[i] == 0;
    char **v = tt_alloc((size_t)tt_size(0, n + 1, (int64_t)sizeof(char *)));
    tt_proc_list list = {v, tt_alloc((size_t)tt_size(blob->len, 1, 1))};
    if (blob->len) memcpy(list.copy, blob->ptr, (size_t)blob->len);
    list.copy[blob->len] = 0;
    int64_t k = 0;
    if (n > 0) v[k++] = list.copy;
    for (int64_t i = 0; i < blob->len && k < n; i++)
        if (list.copy[i] == 0) v[k++] = list.copy + i + 1;
    v[n] = NULL;
    return list;
}

static void tt_proc_unsplit(tt_proc_list *list) {
    tt_free(list->copy);
    tt_free(list->v);
}

static const char *tt_proc_search_path(char **env, bool has_env) {
    const char *fallback = "/bin:/usr/bin";
    if (!has_env) return getenv("PATH") ? getenv("PATH") : fallback;
    for (char **e = env; *e; e++)
        if (strncmp(*e, "PATH=", 5) == 0) return *e + 5;
    return fallback;
}

static char *tt_proc_join(const char *dir, size_t length, const char *program) {
    size_t used = length ? length : 1;
    char *c = tt_alloc((size_t)tt_size((int64_t)used, (int64_t)strlen(program) + 2, 1));
    if (length) memcpy(c, dir, length);
    else c[0] = '.';
    c[used] = '/';
    strcpy(c + used + 1, program);
    return c;
}

static char **tt_proc_candidates(const char *program, const char *path) {
    int64_t n = 1;
    for (const char *p = path; *p; p++) n += *p == ':';
    char **list = tt_alloc((size_t)tt_size(0, n + 1, (int64_t)sizeof(char *)));
    int64_t k = 0;
    if (strchr(program, '/')) {
        list[k++] = strcpy(tt_alloc((size_t)tt_size((int64_t)strlen(program), 1, 1)), program);
    } else {
        const char *at = path;
        for (int64_t i = 0; i < n; i++) {
            const char *end = strchr(at, ':');
            size_t length = end ? (size_t)(end - at) : strlen(at);
            list[k++] = tt_proc_join(at, length, program);
            at += length + (end ? 1 : 0);
        }
    }
    list[k] = NULL;
    return list;
}

static void tt_proc_free_list(char **list) {
    for (char **c = list; *c; c++) tt_free(*c);
    tt_free(list);
}

static int tt_proc_source(int given, int piped, bool nothing, int nul) {
    if (nothing) return nul;
    return piped >= 0 ? piped : given;
}

static bool tt_proc_place(int from, int to) {
    return from == to ? fcntl(to, F_SETFD, 0) != -1 : dup2(from, to) >= 0;
}

static bool tt_proc_redirect(const tt_proc_pipes *p, const tt_proc_order *o) {
    int out_mode = (int)(o->flags >> 3) & 3, err_mode = (int)(o->flags >> 5) & 3;
    int from[3] = {
        tt_proc_source(o->given[0], p->in[0], o->flags & TT_PROC_NULL_IN, p->nul),
        tt_proc_source(o->given[1], p->out[1], out_mode == TT_PROC_NULL, p->nul),
        tt_proc_source(o->given[2], p->err[1], err_mode == TT_PROC_NULL, p->nul),
    };
    for (int i = 1; i < 3; i++)
        if (from[i] >= 0 && from[i] < i && (from[i] = fcntl(from[i], F_DUPFD, 3)) < 0) return false;
    for (int i = 0; i < 3; i++)
        if (from[i] >= 0 && !tt_proc_place(from[i], i)) return false;
    return err_mode != TT_PROC_MERGE || dup2(1, 2) >= 0;
}

static void tt_proc_close_others(int keep) {
    long top = sysconf(_SC_OPEN_MAX);
    if (top < 0 || top > 4096) top = 4096;
    for (int fd = 3; fd < top; fd++)
        if (fd != keep) close(fd);
}

static void tt_proc_exec(const tt_proc_pipes *p, const tt_proc_order *o, const char *cwd, char **argv, char **env, char **found) {
    int saved = 0, bad[2] = {0, 'x'}, theirs[4] = {p->in[1], p->out[0], p->err[0], p->report[0]};
    for (int i = 0; i < 4; i++)
        if (theirs[i] >= 0) close(theirs[i]);
    if (!tt_proc_redirect(p, o)) {
        bad[0] = errno;
        bad[1] = 'd';
    }
    tt_proc_close_others(p->report[1]);
    signal(SIGPIPE, SIG_DFL);
    if (bad[0] == 0 && (o->flags & TT_PROC_SESSION)) setsid();
    if (bad[0] == 0 && cwd && chdir(cwd) != 0) {
        bad[0] = errno;
        bad[1] = 'c';
    }
    if (bad[0] == 0) {
        for (char **c = found; *c; c++) {
            execve(*c, argv, env);
            if (errno != ENOENT && errno != ENOTDIR && saved == 0) saved = errno;
        }
        bad[0] = saved ? saved : errno;
    }
    ssize_t ignored = write(p->report[1], bad, sizeof bad);
    (void)ignored;
    _exit(127);
}

static bool tt_proc_above(int *fd) {
    if (*fd > 2) return true;
    int above = fcntl(*fd, F_DUPFD, 3), err = errno;
    close(*fd);
    errno = err;
    *fd = above;
    return above >= 0;
}

static bool tt_proc_pipe_pair(int pair[2], bool wanted) {
    return !wanted || (pipe(pair) == 0 && tt_proc_above(&pair[0]) && tt_proc_above(&pair[1]));
}

static bool tt_proc_open_end(tt_proc_pipes *p, int pair[2], bool piped, bool nothing) {
    if (!nothing || p->nul >= 0) return tt_proc_pipe_pair(pair, piped);
    p->nul = open("/dev/null", O_RDWR);
    if (p->nul >= 0) return tt_proc_above(&p->nul);
    p->nul = TT_PROC_NO_NULL;
    return false;
}

static void tt_proc_close(int *fd) {
    if (*fd >= 0) close(*fd);
    *fd = -1;
}

static void tt_proc_ended(tt_proc_pipes *p, int *fd) {
    if (p->lent) *fd = -1;
    else tt_proc_close(fd);
}

static void tt_proc_fail(int error) {
    if (error == EINTR || error == EAGAIN) return;
    tt_proc_state = TT_PROC_FAILED;
    tt_proc_error = error;
}

static void tt_proc_read_some(tt_proc_pipes *p, tt_proc_reader *r) {
    char chunk[16384];
    ssize_t n = read(*r->fd, chunk, sizeof chunk);
    if (n > 0) tt_text_put(r->into, chunk, (size_t)n);
    else if (n == 0) tt_proc_ended(p, r->fd);
    else tt_proc_fail(errno);
}

static void tt_proc_write_some(tt_proc_pipes *p, tt_bytes *input, int64_t *sent) {
    ssize_t n = write(p->in[1], input->ptr + *sent, tt_io_most((input->len - *sent)));
    if (n > 0) *sent += n;
    if (n < 0 && errno == EPIPE) *sent = input->len;
    else if (n < 0) tt_proc_fail(errno);
    if (*sent >= input->len) tt_proc_ended(p, &p->in[1]);
}

static int tt_proc_millis(double deadline) {
    if (deadline < 0) return -1;
    double left = (deadline - tt_proc_now()) * 1000.0;
    if (left <= 0) return 0;
    return tt_near_int(ceil(left));
}

static int64_t tt_proc_pump(tt_proc_pipes *p, tt_bytes *input, double deadline, int line) {
    tt_proc_reader readers[2] = {{&p->out[0], &tt_proc_out}, {&p->err[0], &tt_proc_err}};
    int64_t sent = 0;
    while (p->in[1] >= 0 || p->out[0] >= 0 || p->err[0] >= 0) {
        struct pollfd fds[3] = {{p->in[1], POLLOUT, 0}, {p->out[0], POLLIN, 0}, {p->err[0], POLLIN, 0}};
        int most = tt_proc_millis(deadline), ready = TT_WAITED(poll(fds, 3, most));
        if (ready == 0) tt_proc_state = TT_PROC_LATE;
        if (ready < 0) tt_proc_fail(errno);
        if (tt_proc_state || tt_interrupted(line)) return sent;
        if (ready < 0) continue;
        if (fds[0].revents) tt_proc_write_some(p, input, &sent);
        if (fds[0].revents && p->lent && p->in[1] < 0) return sent;
        for (int i = 0; i < 2; i++)
            if (fds[i + 1].revents) tt_proc_read_some(p, &readers[i]);
        if (tt_proc_state) return sent;
    }
    return sent;
}

static int tt_proc_code(int status) { return WIFSIGNALED(status) ? -WTERMSIG(status) : WEXITSTATUS(status); }

static void tt_proc_nap(void) { TT_WAITED(nanosleep(&(struct timespec){0, 2000000}, NULL)); }

static bool tt_proc_gone(pid_t pid, int *status) {
    for (int i = 0; i < 125; i++) {
        if (waitpid(pid, status, WNOHANG) != 0) return true;
        tt_proc_nap();
    }
    kill(pid, SIGKILL);
    return false;
}

static int tt_proc_wait(pid_t pid, double deadline, int line) {
    int status = 0;
    bool done = false;
    while (!done && !tt_proc_state && !tt_unwinding && deadline >= 0) {
        done = waitpid(pid, &status, WNOHANG) != 0;
        if (!done && tt_proc_now() >= deadline) tt_proc_state = TT_PROC_LATE;
        if (!done && !tt_proc_state && !tt_interrupted(line)) tt_proc_nap();
    }
    if (!done) {
        if (tt_proc_state) kill(pid, SIGKILL);
        do done = (tt_unwinding || tt_interrupted(line)) && tt_proc_gone(pid, &status);
        while (!done && TT_WAITED(waitpid(pid, &status, 0)) < 0 && errno == EINTR);
    }
    return tt_proc_code(status);
}

static void tt_proc_nonblocking(tt_proc_pipes *p) {
    int *ends[3] = {&p->in[1], &p->out[0], &p->err[0]};
    for (int i = 0; i < 3; i++)
        if (*ends[i] >= 0) fcntl(*ends[i], F_SETFL, fcntl(*ends[i], F_GETFL) | O_NONBLOCK);
}

static void tt_proc_clear(void) {
    tt_proc_out = (tt_text){0};
    tt_proc_err = (tt_text){0};
}

static int64_t tt_proc_exchange(tt_proc_pipes *p, tt_bytes *input, double deadline, int line) {
    tt_proc_clear();
    tt_proc_state = 0;
    tt_proc_nonblocking(p);
    return tt_proc_pump(p, input, deadline, line);
}

static int64_t tt_proc_supervise(tt_proc_pipes *p, pid_t pid, tt_bytes *input, double timeout, int line) {
    double deadline = timeout < 0 ? -1.0 : tt_proc_now() + timeout;
    tt_proc_exchange(p, input, deadline, line);
    tt_proc_close(&p->in[1]);
    tt_proc_close(&p->out[0]);
    tt_proc_close(&p->err[0]);
    return tt_proc_wait(pid, deadline, line);
}

static bool tt_proc_open_pipes(tt_proc_pipes *p, int64_t flags) {
    int out_mode = (int)(flags >> 3) & 3, err_mode = (int)(flags >> 5) & 3;
    *p = (tt_proc_pipes){.in = {-1, -1}, .out = {-1, -1}, .err = {-1, -1}, .report = {-1, -1}, .nul = -1};
    return tt_proc_open_end(p, p->in, flags & TT_PROC_INPUT, flags & TT_PROC_NULL_IN) &&
           tt_proc_open_end(p, p->out, out_mode == TT_PROC_PIPE, out_mode == TT_PROC_NULL) &&
           tt_proc_open_end(p, p->err, err_mode == TT_PROC_PIPE, err_mode == TT_PROC_NULL) &&
           tt_proc_pipe_pair(p->report, true) && fcntl(p->report[1], F_SETFD, FD_CLOEXEC) != -1;
}

static void tt_proc_close_parent_ends(tt_proc_pipes *p) {
    tt_proc_close(&p->report[1]);
    tt_proc_close(&p->in[0]);
    tt_proc_close(&p->out[1]);
    tt_proc_close(&p->err[1]);
    tt_proc_close(&p->nul);
}

static void tt_proc_reap_left(void) {
    int kept = 0;
    for (int i = 0; i < tt_proc_left_count; i++)
        if (waitpid(tt_proc_left_pids[i], NULL, WNOHANG) == 0) tt_proc_left_pids[kept++] = tt_proc_left_pids[i];
    tt_proc_left_count = kept;
}

static void tt_proc_left_free(void) {
    tt_free(tt_proc_left_pids);
    tt_proc_left_pids = NULL;
    tt_proc_left_count = 0;
}

static void tt_fs_proc_leave(int pid, int line) {
    (void)line;
    if (waitpid(pid, NULL, WNOHANG) != 0) return;
    tt_proc_reap_left();
    if (tt_proc_left_pids == NULL) tt_on_exit(tt_proc_left_free);
    tt_proc_left_pids = tt_realloc(tt_proc_left_pids, (size_t)tt_size(tt_proc_left_count, 1, (int64_t)sizeof(int)));
    tt_proc_left_pids[tt_proc_left_count++] = pid;
}

static pid_t tt_proc_launch(tt_proc_pipes *p, const tt_proc_order *o, int line) {
    bool has_env = o->flags & TT_PROC_ENV, moves = o->flags & TT_PROC_CWD;
    tt_proc_list argv = tt_proc_split(o->args, true), envp = {NULL, NULL};
    tt_proc_reap_left();
    if (has_env) envp = tt_proc_split(o->env, false);
    char **found = tt_proc_candidates(argv.v[0], tt_proc_search_path(envp.v, has_env));
    char *where = moves ? tt_path_cstr(o->cwd, line) : NULL;
    pid_t pid = -1;
    if (!moves || where) {
        bool piped = tt_proc_open_pipes(p, o->flags);
        if (piped) tt_out_flush();
        if (piped) pid = fork();
        if (pid == 0) tt_proc_exec(p, o, where, argv.v, has_env ? envp.v : TT_PROC_ENVIRON, found);
        int err = errno, bad[2] = {0, 0};
        const char *about = p->nul == TT_PROC_NO_NULL ? "/dev/null" : NULL;
        tt_proc_close_parent_ends(p);
        ssize_t got = -1;
        if (pid > 0) {
            do got = TT_WAITED(read(p->report[0], bad, sizeof bad));
            while (got < 0 && errno == EINTR);
        }
        tt_proc_close(&p->report[0]);
        if (pid < 0 || got > 0) {
            if (pid > 0) TT_WAITED(waitpid(pid, NULL, 0));
            if (bad[1] == 'c') about = where;
            if (bad[1] == 'x') about = argv.v[0];
            tt_str name = about ? tt_outside_cstr(about, line) : tt_no_str();
            tt_raise_os(pid < 0 ? err : bad[0], about ? &name : NULL, line);
            tt_drop_str(&name);
            tt_proc_close(&p->in[1]);
            tt_proc_close(&p->out[0]);
            tt_proc_close(&p->err[0]);
            pid = -1;
        }
    }
    tt_free(where);
    tt_proc_free_list(found);
    tt_proc_unsplit(&argv);
    if (has_env) tt_proc_unsplit(&envp);
    return pid;
}

static void tt_proc_stopped(int line) {
    if (!tt_unwinding && !tt_interrupted(line) && tt_proc_state != TT_PROC_FAILED) return;
    if (!tt_unwinding) tt_raise_os(tt_proc_error, NULL, line);
    tt_free(tt_proc_out.ptr);
    tt_free(tt_proc_err.ptr);
    tt_proc_clear();
}

static int64_t tt_fs_proc_run(
    tt_str *args, tt_str *env, tt_str *cwd, tt_bytes *input, int64_t flags, double timeout, int in, int out, int err,
    int line) {
    tt_proc_pipes p = {0};
    tt_proc_clear();
    tt_proc_state = 0;
    pid_t pid = tt_proc_launch(&p, &(tt_proc_order){args, env, cwd, flags, {in, out, err}}, line);
    int64_t code = pid < 0 ? 0 : tt_proc_supervise(&p, pid, input, timeout, line);
    tt_proc_stopped(line);
    return code;
}

static int64_t tt_fs_proc_state(int line) {
    (void)line;
    return tt_proc_state;
}

static tt_bytes tt_proc_take(tt_text *text) {
    tt_bytes r = tt_str_alloc((int64_t)text->len, (int64_t)text->len);
    if (text->len) memcpy(r.ptr, text->ptr, text->len);
    tt_free(text->ptr);
    *text = (tt_text){0};
    return r;
}

static tt_bytes tt_fs_proc_out(int line) {
    (void)line;
    return tt_proc_take(&tt_proc_out);
}

static tt_bytes tt_fs_proc_err(int line) {
    (void)line;
    return tt_proc_take(&tt_proc_err);
}

static TT_THREAD int tt_proc_ends[3];
static TT_THREAD int tt_proc_asked;

static int64_t tt_fs_proc_start(
    tt_str *args, tt_str *env, tt_str *cwd, int64_t flags, int in, int out, int err, int line) {
    tt_proc_pipes p = {0};
    pid_t started = tt_proc_launch(&p, &(tt_proc_order){args, env, cwd, flags, {in, out, err}}, line);
    int ends[3] = {p.in[1], p.out[0], p.err[0]};
    for (int i = 0; i < 3; i++) {
        tt_proc_ends[i] = started < 0 ? -1 : ends[i];
        if (tt_proc_ends[i] >= 0) fcntl(ends[i], F_SETFD, FD_CLOEXEC);
    }
    return started;
}

static int64_t tt_fs_proc_end(int which, int line) {
    (void)line;
    tt_proc_asked = which;
    return tt_proc_ends[which];
}

static void tt_fs_proc_undo(int pid, int line) {
    (void)line;
    for (int i = tt_proc_asked; i < 3; i++) tt_proc_close(&tt_proc_ends[i]);
    kill(pid, SIGKILL);
    while (TT_WAITED(waitpid(pid, NULL, 0)) < 0 && errno == EINTR) {}
}

static int64_t tt_fs_proc_talk(
    int in, int out, int err, tt_bytes *input, double timeout, int line) {
    int ends[3] = {in, out, err};
    tt_proc_pipes p = {.in = {-1, in}, .out = {out, -1}, .err = {err, -1}, .lent = true};
    int64_t sent = tt_proc_exchange(&p, input, timeout < 0 ? -1.0 : tt_proc_now() + timeout, line);
    for (int i = 0; i < 3; i++)
        if (ends[i] >= 0) fcntl(ends[i], F_SETFL, fcntl(ends[i], F_GETFL) & ~O_NONBLOCK);
    tt_proc_stopped(line);
    return sent;
}

static int64_t tt_fs_proc_reap(int pid, double timeout, int line) {
    double deadline = tt_proc_now() + timeout;
    int status = 0;
    pid_t ended = 0;
    tt_proc_state = 0;
    while (ended == 0 && !tt_interrupted(line)) {
        ended = timeout < 0 ? TT_WAITED(waitpid(pid, &status, 0)) : waitpid(pid, &status, WNOHANG);
        if (ended < 0 && errno == EINTR) ended = 0;
        else if (ended == 0 && tt_proc_now() >= deadline) {
            tt_proc_state = TT_PROC_LATE;
            return 0;
        } else if (ended == 0) tt_proc_nap();
    }
    return ended > 0 ? tt_proc_code(status) : 0;
}

static void tt_fs_proc_signal(int pid, int number, int line) {
    if (kill(pid, number) != 0 && errno != ESRCH) tt_raise_os(errno, NULL, line);
}

static void tt_fs_proc_replace(tt_str *file, tt_str *args, tt_str *env, int64_t flags, int line) {
    char *given[2] = {tt_path_cstr(file, line), NULL};
    if (!given[0]) return;
    bool own_env = flags & TT_PROC_ENV, absent = true;
    tt_proc_list words = tt_proc_split(args, true), pairs = {NULL, NULL};
    if (own_env) pairs = tt_proc_split(env, false);
    char **tried = given, *failed = given[0];
    if (flags & TT_PROC_SEARCH) tried = tt_proc_candidates(given[0], tt_proc_search_path(pairs.v, own_env));
    int err = 0;
    tt_out_flush();
    for (char **c = tried; *c; c++) {
        execve(*c, words.v, own_env ? pairs.v : TT_PROC_ENVIRON);
        if (!absent) continue;
        err = errno;
        failed = *c;
        absent = err == ENOENT || err == ENOTDIR;
    }
    tt_str where = tt_outside_cstr(failed, line);
    tt_raise_os(err, own_env ? &where : NULL, line);
    tt_drop_str(&where);
    if (tried != given) tt_proc_free_list(tried);
    tt_free(given[0]);
    tt_proc_unsplit(&words);
    if (own_env) tt_proc_unsplit(&pairs);
}

static int64_t tt_proc_system(tt_str *command, int line) {
    char *c = tt_path_cstr(command, line);
    if (!c) return -1;
    tt_out_flush();
    int status = TT_WAITED(system(c));
    tt_free(c);
    return status;
}

static int64_t tt_proc_nice(int increment, int line) {
    errno = 0;
    int now = nice(increment);
    if (now == -1 && errno != 0) tt_raise_os(errno, NULL, line);
    return now;
}

static int64_t tt_proc_exit_code(int status, int line) {
    if (WIFEXITED(status) || WIFSIGNALED(status)) return tt_proc_code(status);
    char said[64];
    if (WIFSTOPPED(status)) snprintf(said, sizeof said, "process stopped by delivery of signal %d", WSTOPSIG(status));
    else snprintf(said, sizeof said, "invalid wait status: %d", status);
    tt_raise(TT_VALUE_ERROR, said, line);
    return 0;
}
