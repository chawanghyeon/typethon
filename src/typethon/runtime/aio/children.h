#define TT_LOST_STATUS (255 << 8)

typedef struct tt_child tt_child;

struct tt_child {
    tt_syncobj *home;
    pid_t pid;
    int code, ends[3];
    bool done;
    tt_child *next, *prev;
};

static tt_child *tt_children;
static volatile sig_atomic_t tt_child_ended;
static struct sigaction tt_child_before;

static tt_child *tt_child_of(tt_sync *h) { return h->obj->extra; }

static void tt_on_child(int sig) {
    int saved = errno;
    tt_child_ended = 1;
    tt_wake_poke();
    errno = saved;
}

static void tt_child_finish(tt_child *c, int status) {
    c->done = true;
    c->code = tt_proc_code(status);
    if (c->prev) c->prev->next = c->next;
    else tt_children = c->next;
    if (c->next) c->next->prev = c->prev;
    tt_sync_rouse(c->home, 1);
    tt_sync_release(c->home);
}

static void tt_children_look(void) {
    if (!tt_child_ended) return;
    tt_child_ended = 0;
    for (tt_child *c = tt_children, *next = NULL; c; c = next) {
        int status = TT_LOST_STATUS;
        next = c->next;
        pid_t got = waitpid(c->pid, &status, WNOHANG);
        if (got > 0 || (got < 0 && errno == ECHILD)) tt_child_finish(c, status);
    }
}

static void tt_children_cut(void) {
    while (tt_children) {
        int status = TT_LOST_STATUS;
        kill(tt_children->pid, SIGKILL);
        while (waitpid(tt_children->pid, &status, 0) < 0 && errno == EINTR) {}
        tt_child_finish(tt_children, status);
    }
    sigaction(SIGCHLD, &tt_child_before, NULL);
    tt_child_turn = tt_child_close_all = NULL;
}

static void tt_children_hear(void) {
    struct sigaction ended = {.sa_handler = tt_on_child, .sa_flags = SA_RESTART | SA_NOCLDSTOP};
    if (tt_child_turn) return;
    sigemptyset(&ended.sa_mask);
    sigaction(SIGCHLD, &ended, &tt_child_before);
    tt_child_turn = tt_children_look;
    tt_child_close_all = tt_children_cut;
}

static void tt_child_drop(void *extra) {
    tt_child *c = extra;
    for (int i = 0; i < 3; i++) tt_proc_close(&c->ends[i]);
    tt_free(c);
}

static void tt_child_start(tt_sync *h, tt_str *args, tt_str *env, tt_str *cwd, int64_t flags, int line) {
    tt_proc_pipes p = {0};
    tt_proc_order wanted = {args, env, cwd, flags};
    tt_children_hear();
    pid_t started = tt_proc_launch(&p, &wanted, line);
    if (started < 0) return;
    tt_child *c = tt_alloc(sizeof(tt_child));
    *c = (tt_child){.home = h->obj, .pid = started, .ends = {p.in[1], p.out[0], p.err[0]}, .next = tt_children};
    if (tt_children) tt_children->prev = c;
    tt_children = c;
    h->obj->refs++;
    h->obj->extra = c;
    h->obj->drop_extra = tt_child_drop;
}

static bool tt_child_pipe(tt_sync *h, int64_t which, tt_sync *into, int line) {
    int *end = &tt_child_of(h)->ends[which], fd = *end;
    if (fd < 0) return false;
    *end = -1;
    tt_sock_nonblock(fd);
    tt_wire_open(tt_wire_new(into->obj), fd, which != 0, which == 0);
    return true;
}

static bool tt_child_done(tt_sync *h, int line) { return tt_child_of(h)->done; }

static int64_t tt_child_code(tt_sync *h, int line) { return tt_child_of(h)->code; }

static int64_t tt_child_pid(tt_sync *h, int line) { return tt_child_of(h)->pid; }

static void tt_child_signal(tt_sync *h, int64_t sig, int line) {
    if (kill(tt_child_of(h)->pid, (int)sig) != 0) tt_raise_os(errno, NULL, line);
}
