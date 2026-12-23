#ifdef SO_REUSEPORT
#define TT_SHARED_PORT SO_REUSEPORT
#else
#define TT_SHARED_PORT 0x0200
#endif
#define TT_EAR_REST_NS 1000000000

enum { TT_LISTEN_REUSED = 1, TT_LISTEN_SHARED = 2 };
enum { TT_SERVER_CLOSED = 1, TT_SERVER_DONE, TT_SERVER_LEAVABLE, TT_SERVER_SETTLED };

typedef struct tt_server tt_server;
typedef struct tt_caller tt_caller;

typedef struct {
    int fd;
    tt_task alarm, rested;
    tt_sleep rest;
    tt_server *server;
    tt_endpoint name;
} tt_ear;

struct tt_caller {
    int fd;
    tt_caller *next;
};

struct tt_server {
    tt_syncobj *home;
    tt_lookup names;
    tt_ear *ears;
    int64_t count, backlog, active, flags;
    tt_caller *callers, *newest;
    bool settled, closed;
    tt_fault fault;
    tt_server *next, *prev;
};

static tt_server *tt_servers;

static tt_server *tt_server_of(tt_sync *h) { return h->obj->extra; }

static void tt_server_shut(tt_server *s) {
    if (s->closed) return;
    s->closed = true;
    for (int64_t i = 0; i < s->count; i++) {
        tt_ear *ear = &s->ears[i];
        tt_fd_cancel(ear->fd, false, &ear->alarm);
        tt_sleep_cancel(&ear->rest);
        close(ear->fd);
        ear->fd = -1;
    }
    if (s->prev) s->prev->next = s->next;
    else tt_servers = s->next;
    if (s->next) s->next->prev = s->prev;
    tt_sync_rouse(s->home, 0);
    tt_sync_rouse(s->home, 1);
}

static void tt_servers_cut(void) {
    while (tt_servers) tt_server_shut(tt_servers);
    tt_wires_cut();
}

static int tt_server_answer(tt_server *s) {
    tt_caller *caller = s->callers;
    if (!caller) return -1;
    int fd = caller->fd;
    s->callers = caller->next;
    if (!s->callers) s->newest = NULL;
    tt_free(caller);
    return fd;
}

static void tt_server_drop(void *extra) {
    tt_server *s = extra;
    s->home->refs++;
    tt_server_shut(s);
    s->home->refs--;
    for (int fd = tt_server_answer(s); fd >= 0; fd = tt_server_answer(s)) close(fd);
    tt_lookup_drop(&s->names);
    tt_free(s->ears);
    tt_free(s->fault.text.ptr);
    tt_free(s);
}

static void tt_server_queue(tt_server *s, int fd) {
    tt_caller *caller = tt_alloc(sizeof(tt_caller));
    *caller = (tt_caller){fd, NULL};
    tt_sock_nonblock(fd);
    if (s->newest) s->newest->next = caller;
    else s->callers = caller;
    s->newest = caller;
}

static void tt_ear_arm(tt_ear *ear) {
    if (!tt_fd_wait(ear->fd, false, &ear->alarm, false)) return;
    tt_drop_raised();
    tt_alarm_after(&ear->rest, &ear->rested, TT_EAR_REST_NS);
}

static bool tt_ear_rested(void *frame, tt_task *self) {
    tt_ear_arm(frame);
    return true;
}

static bool tt_ear_hear(void *frame, tt_task *self) {
    tt_ear *ear = frame;
    tt_server *s = ear->server;
    int code = 0;
    for (int64_t i = 0; i <= s->backlog && code == 0; i++) {
        int fd = accept(ear->fd, NULL, NULL);
        if (fd < 0) code = errno;
        else tt_server_queue(s, fd);
    }
    if (s->callers) tt_sync_rouse(s->home, 0);
    if (code == 0 || code == ECONNABORTED || tt_would_block(code)) tt_ear_arm(ear);
    else tt_alarm_after(&ear->rest, &ear->rested, TT_EAR_REST_NS);
    return false;
}

static void tt_server_refused(tt_server *s, struct sockaddr *address, int code) {
    tt_text t = {0};
    char said[160];
    int n = snprintf(said, sizeof said, "[Errno %d] error while attempting to bind on address ", code);
    tt_text_put(&t, said, (size_t)n);
    tt_address_put(&t, address);
    n = TT_PYTHON < 312 ? snprintf(said, sizeof said, ": %s", strerror(code))
                        : snprintf(said, sizeof said, ": [errno %d] %s", code, strerror(code));
    for (int i = 0; i < n; i++) said[i] = (char)tt_tolower((unsigned char)said[i]);
    tt_text_put(&t, said, (size_t)n);
    tt_fault_set(&s->fault, tt_errno_kind(code), t.ptr, t.len);
    tt_free(t.ptr);
}

static void tt_server_bind(tt_server *s, struct addrinfo *to) {
    int fd = socket(to->ai_family, to->ai_socktype, to->ai_protocol);
    if (fd < 0) return;
    tt_sock_nonblock(fd);
    if (s->flags & TT_LISTEN_REUSED) tt_sock_allow(fd, SOL_SOCKET, SO_REUSEADDR);
    if (s->flags & TT_LISTEN_SHARED) tt_sock_allow(fd, SOL_SOCKET, TT_SHARED_PORT);
    if (to->ai_family == AF_INET6) tt_sock_allow(fd, IPPROTO_IPV6, IPV6_V6ONLY);
    if (bind(fd, to->ai_addr, to->ai_addrlen) != 0) {
        int code = errno;
        close(fd);
        if (code != EADDRNOTAVAIL) tt_server_refused(s, to->ai_addr, code);
        return;
    }
    tt_ear *ear = &s->ears[s->count++];
    struct sockaddr_storage bound;
    socklen_t size = sizeof bound;
    *ear = (tt_ear){.fd = fd, .server = s, .alarm = tt_alarm(tt_ear_hear, ear), .rested = tt_alarm(tt_ear_rested, ear)};
    if (getsockname(fd, (struct sockaddr *)&bound, &size) == 0)
        ear->name.port = tt_sock_address(&bound, ear->name.host, sizeof ear->name.host);
}

static void tt_server_unbound(tt_server *s) {
    tt_text t = {0};
    const char *said = "could not bind on any address out of [";
    tt_text_put(&t, said, strlen(said));
    for (struct addrinfo *a = s->names.found; a; a = a->ai_next) {
        tt_address_put(&t, a->ai_addr);
        if (a->ai_next) tt_text_put(&t, ", ", 2);
    }
    tt_text_put(&t, "]", 1);
    tt_fault_set(&s->fault, TT_O_S_ERROR, t.ptr, t.len);
    tt_free(t.ptr);
}

static void tt_server_start(tt_server *s) {
    int64_t most = 0;
    for (struct addrinfo *a = s->names.found; a; a = a->ai_next) most++;
    s->ears = tt_alloc((size_t)tt_size(0, most, (int64_t)sizeof(tt_ear)));
    for (struct addrinfo *a = s->names.found; a && !s->fault.set; a = a->ai_next) tt_server_bind(s, a);
    if (s->count == 0) tt_server_unbound(s);
    for (int64_t i = 0; i < s->count && !s->fault.set; i++) {
        if (listen(s->ears[i].fd, (int)s->backlog) != 0) tt_fault_errno(&s->fault, errno);
    }
    for (int64_t i = 0; i < s->count && !s->fault.set; i++) tt_ear_arm(&s->ears[i]);
}

static void tt_server_named(void *owner) {
    tt_server *s = owner;
    s->settled = true;
    if (s->names.code != 0) tt_lookup_blame(&s->names, &s->fault);
    else tt_server_start(s);
    if (s->fault.set) tt_server_shut(s);
    else tt_sync_rouse(s->home, 1);
}

static void tt_server_listen(tt_sync *h, tt_str *host, int64_t port, int64_t backlog, int64_t flags, int line) {
    if (port < 0 || port > 65535) {
        tt_raise(TT_OVERFLOW_ERROR, "bind(): port must be 0-65535.", line);
        return;
    }
    tt_server *s = tt_alloc(sizeof(tt_server));
    *s = (tt_server){.home = h->obj, .flags = flags, .next = tt_servers};
    s->names.ready = tt_server_named;
    s->names.owner = s;
    s->backlog = backlog < 0 ? 0 : backlog > 65535 ? 65535 : backlog;
    if (tt_servers) tt_servers->prev = s;
    tt_servers = s;
    h->obj->extra = s;
    h->obj->drop_extra = tt_server_drop;
    tt_wire_close_all = tt_servers_cut;
    tt_lookup_start(&s->names, host, port, AI_PASSIVE);
}

static void tt_server_left(tt_syncobj *home) {
    tt_server *s = home->extra;
    s->active--;
    if (s->closed) tt_sync_rouse(home, 1);
    tt_sync_release(home);
}

static bool tt_server_take(tt_sync *h, tt_sync *into, int line) {
    tt_server *s = tt_server_of(h);
    int fd = tt_server_answer(s);
    if (fd < 0) return false;
    tt_wire *w = tt_wire_new(into->obj);
    w->server = s->home;
    w->left = tt_server_left;
    s->home->refs++;
    s->active++;
    tt_wire_named(w, fd);
    tt_wire_open(w, fd, true, true);
    return true;
}

static bool tt_server_is(tt_sync *h, int64_t which, int line) {
    tt_server *s = tt_server_of(h);
    if (which == TT_SERVER_SETTLED) return s->settled;
    if (which == TT_SERVER_CLOSED || (which == TT_SERVER_LEAVABLE && TT_PYTHON < 312)) return s->closed;
    return s->closed && s->active == 0 && !s->callers;
}

static void tt_server_check(tt_sync *h, int line) { tt_fault_raise(&tt_server_of(h)->fault, line); }

static void tt_server_close(tt_sync *h, int line) { tt_server_shut(tt_server_of(h)); }

static void tt_server_dismiss(tt_sync *h, int line) {
    for (tt_wire *w = tt_wires; w; w = w->next) {
        if (w->server == h->obj) tt_wire_shut(w);
    }
}

static void tt_server_finish(tt_sync *h, int line) {
    if (TT_PYTHON >= 313) tt_server_dismiss(h, line);
}

static int64_t tt_server_count(tt_sync *h, int line) { return tt_server_of(h)->closed ? 0 : tt_server_of(h)->count; }

static tt_str tt_server_host(tt_sync *h, int64_t i, int line) {
    const char *host = tt_server_of(h)->ears[i].name.host;
    return tt_str_new(host, (int64_t)strlen(host));
}

static int64_t tt_server_port(tt_sync *h, int64_t i, int line) { return tt_server_of(h)->ears[i].name.port; }
