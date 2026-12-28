#define TT_WIRE_CHUNK 262144
#define TT_WIRE_HIGH 65536
#define TT_WIRE_LOW 16384

enum { TT_WIRE_EOF = 1, TT_WIRE_CLOSING, TT_WIRE_LOST, TT_WIRE_PAUSED, TT_WIRE_SETTLED, TT_WIRE_READS };

typedef struct {
    char *ptr;
    int64_t at, len, cap;
} tt_stock;

typedef struct {
    bool set;
    tt_error kind;
    int code;
    tt_text text;
} tt_fault;

typedef struct {
    char host[INET6_ADDRSTRLEN + 1];
    int port;
} tt_endpoint;

typedef struct {
    tt_job *job;
    tt_task alarm;
    void (*ready)(void *);
    void *owner;
} tt_lookup;

typedef struct tt_wire tt_wire;

typedef struct {
    tt_wire *wire;
    tt_lookup names;
    struct addrinfo *at;
    tt_task alarm;
    tt_fault first;
    tt_text all;
    int fd, tried;
    bool same;
} tt_dial;

struct tt_wire {
    int fd;
    bool reads, writes, eof, held, paused, closing, gone, lost, finished, flushing, settled, ending, relayed;
    int64_t limit;
    tt_stock in, out;
    tt_task reader, writer, last;
    tt_fault fault;
    tt_endpoint peer, own;
    tt_syncobj *home, *server;
    void (*left)(tt_syncobj *);
    tt_dial *dial;
    tt_wire *next, *prev;
};

static TT_THREAD tt_wire *tt_wires;

#define TT_EACH_WIRE(w) for (tt_wire *w = tt_wires; w; w = w->next)

static bool tt_would_block(int code) { return code == EAGAIN || code == EWOULDBLOCK || code == EINTR; }

static int64_t tt_stock_len(tt_stock *s) { return s->len - s->at; }

static void tt_stock_drop(tt_stock *s) {
    tt_free(s->ptr);
    *s = (tt_stock){0};
}

static void tt_stock_skip(tt_stock *s, int64_t n) {
    s->at += n;
    if (s->at < s->len) return;
    s->at = s->len = 0;
    if (s->cap > TT_WIRE_HIGH) tt_stock_drop(s);
}

static void tt_stock_put(tt_stock *s, const char *p, int64_t n) {
    if (n > s->cap - s->len && s->at >= s->cap / 2 && s->at > 0) {
        s->len -= s->at;
        memmove(s->ptr, s->ptr + s->at, (size_t)s->len);
        s->at = 0;
    }
    if (n > s->cap - s->len) {
        s->cap = tt_grown(s->cap, tt_size(s->len, 1, n), 4096);
        s->ptr = tt_realloc(s->ptr, (size_t)s->cap);
    }
    memcpy(s->ptr + s->len, p, (size_t)n);
    s->len += n;
}

static void tt_fault_set(tt_fault *f, tt_error kind, int code, const char *text, size_t n) {
    if (f->set) return;
    f->set = true;
    f->kind = kind;
    f->code = code;
    tt_text_put(&f->text, text, n);
}

static void tt_fault_errno(tt_fault *f, int code) {
    char said[160];
    int n = snprintf(said, sizeof said, "[Errno %d] %s", code, strerror(code));
    tt_fault_set(f, tt_errno_kind(code), code, said, (size_t)n);
}

static void tt_fault_raise(tt_fault *f, int line) {
    if (!f->set) return;
    tt_str said = tt_str_view(f->text.ptr, (int64_t)f->text.len);
    if (said.len == 0) tt_raise_empty(f->kind, line);
    else if (f->code) tt_raise_numbered(f->kind, f->code, tt_past_errno(said), line);
    else tt_raise_str(f->kind, said, line);
}

static tt_task tt_alarm(bool (*poll)(void *, tt_task *), void *frame) {
    return (tt_task){.poll = poll, .frame = frame, .state = TT_TASK_WAITING, .alarm = true};
}

static void tt_alarm_after(tt_sleep *s, tt_task *alarm, int64_t ns) {
    *s = (tt_sleep){.due = tt_loop_now() + ns, .armed = true};
    tt_timer_add(s, alarm);
}

static void tt_address_put(tt_text *t, struct sockaddr *address) {
    char host[INET6_ADDRSTRLEN + 1], text[128];
    int port = tt_sock_address(address, host, sizeof host);
    int n = snprintf(text, sizeof text, "('%s', %d", host, port);
    tt_text_put(t, text, (size_t)n);
    if (address->sa_family == AF_INET6) {
        struct sockaddr_in6 *six = (struct sockaddr_in6 *)address;
        n = snprintf(text, sizeof text, ", %u, %u", (unsigned)ntohl(six->sin6_flowinfo), (unsigned)six->sin6_scope_id);
        tt_text_put(t, text, (size_t)n);
    }
    tt_text_put(t, ")", 1);
}

static char *tt_host_of(tt_str *host, int line) { return host->len > 0 ? tt_text_cstr(host, line) : NULL; }

static bool tt_lookup_done(void *frame, tt_task *self) {
    tt_lookup *l = frame;
    l->ready(l->owner);
    return true;
}

static void tt_lookup_start(tt_lookup *l, char *host, int64_t port, int flags) {
    l->alarm = tt_alarm(tt_lookup_done, l);
    l->job = tt_job_new(host, port, host ? flags | AI_NUMERICHOST : flags);
    tt_free(host);
    tt_job_look(l->job);
    if (l->job->code == 0 || !l->job->host) {
        l->ready(l->owner);
        return;
    }
    l->job->flags = flags;
    tt_job_send(l->job, &l->alarm);
}

static void tt_lookup_blame(tt_lookup *l, tt_fault *f) {
    char said[256];
    int n = snprintf(said, sizeof said, "[Errno %d] %s", l->job->code, gai_strerror(l->job->code));
    tt_fault_set(f, TT_O_S_ERROR, l->job->code, said, (size_t)n);
}

static tt_wire *tt_wire_of(tt_sync *h) { return h->obj->extra; }

static void tt_wire_deafen(tt_wire *w, bool write) { tt_fd_cancel(w->fd, write, write ? &w->writer : &w->reader); }

static void tt_wire_unplug(tt_wire *w) {
    if (w->fd < 0) return;
    tt_wire_deafen(w, false);
    tt_wire_deafen(w, true);
    close(w->fd);
    w->fd = -1;
    if (w->prev) w->prev->next = w->next;
    else tt_wires = w->next;
    if (w->next) w->next->prev = w->prev;
    w->next = w->prev = NULL;
    tt_syncobj *server = w->server;
    w->server = NULL;
    if (server) w->left(server);
}

static void tt_wire_settle(tt_wire *w) {
    w->settled = w->lost = w->closing = w->gone = true;
    if (!w->fault.set) w->eof = true;
    tt_wire_unplug(w);
    tt_sync_rouse(w->home, 0);
    tt_sync_rouse(w->home, 1);
}

static bool tt_wire_last(void *frame, tt_task *self) {
    tt_wire *w = frame;
    tt_syncobj *home = w->home;
    if (!w->reads && !w->relayed) {
        w->relayed = true;
        tt_task_wake(self);
        return true;
    }
    w->ending = false;
    tt_wire_settle(w);
    tt_sync_release(home);
    return true;
}

static void tt_wire_soon(tt_wire *w) {
    w->gone = w->ending = true;
    w->home->refs++;
    tt_task_wake(&w->last);
}

static void tt_wire_shut(tt_wire *w) {
    if (w->closing) return;
    w->closing = true;
    if (w->reads || !w->flushing) tt_wire_deafen(w, false);
    if (!w->flushing) tt_wire_soon(w);
}

static void tt_wire_sever(tt_wire *w) {
    if (w->gone) return;
    bool flushing = w->flushing;
    w->closing = true;
    w->flushing = false;
    tt_wire_deafen(w, false);
    tt_wire_deafen(w, true);
    tt_stock_drop(&w->out);
    tt_wire_soon(w);
    if (flushing) tt_sync_release(w->home);
}

static void tt_wire_fail(tt_wire *w, int code) {
    if (w->gone) return;
    tt_fault_errno(&w->fault, code);
    tt_wire_sever(w);
}

static bool tt_wire_deserted(void *frame, tt_task *self) {
    tt_wire *w = frame;
    if (w->flushing) {
        tt_fault_set(&w->fault, TT_BROKEN_PIPE_ERROR, 0, "", 0);
        tt_wire_sever(w);
    }
    tt_wire_shut(w);
    return true;
}

static void tt_wire_arm(tt_wire *w, bool write) {
    if (!tt_fd_wait(w->fd, write, write ? &w->writer : &w->reader, false)) return;
    tt_drop_raised();
    tt_wire_fail(w, EPIPE);
}

static bool tt_wire_hear(void *frame, tt_task *self) {
    static char chunk[TT_WIRE_CHUNK];
    tt_wire *w = frame;
    ssize_t n = read(w->fd, chunk, sizeof chunk);
    int code = n < 0 ? errno : 0;
    if (tt_would_block(code)) {
        tt_wire_arm(w, false);
        return false;
    }
    if (code != 0) {
        tt_wire_fail(w, code);
        return false;
    }
    tt_sync_rouse(w->home, 0);
    if (n == 0) {
        w->eof = true;
        if (!w->writes) tt_wire_shut(w);
        return false;
    }
    tt_stock_put(&w->in, chunk, n);
    w->held = tt_stock_len(&w->in) - w->limit > w->limit;
    if (!w->held) tt_wire_arm(w, false);
    return false;
}

static void tt_wire_flushed(tt_wire *w) {
    tt_syncobj *home = w->home;
    w->flushing = false;
    if (w->closing) tt_wire_settle(w);
    else if (w->finished) shutdown(w->fd, SHUT_WR);
    tt_sync_release(home);
}

static bool tt_wire_flush(void *frame, tt_task *self) {
    tt_wire *w = frame;
    ssize_t n = write(w->fd, w->out.ptr + w->out.at, tt_io_most(tt_stock_len(&w->out)));
    int code = n < 0 ? errno : 0;
    if (tt_would_block(code)) {
        tt_wire_arm(w, true);
        return false;
    }
    if (code != 0) {
        tt_wire_fail(w, code);
        return false;
    }
    tt_stock_skip(&w->out, n);
    int64_t left = tt_stock_len(&w->out);
    if (w->paused && left <= TT_WIRE_LOW) {
        w->paused = false;
        tt_sync_rouse(w->home, 1);
    }
    if (left > 0) tt_wire_arm(w, true);
    else tt_wire_flushed(w);
    return false;
}

static void tt_dial_free(tt_dial *d) {
    if (!d) return;
    if (d->fd >= 0) {
        tt_fd_cancel(d->fd, true, &d->alarm);
        close(d->fd);
    }
    tt_job_leave(d->names.job);
    tt_free(d->first.text.ptr);
    tt_free(d->all.ptr);
    tt_free(d);
}

static void tt_wire_drop(void *extra) {
    tt_wire *w = extra;
    tt_wire_unplug(w);
    tt_dial_free(w->dial);
    tt_stock_drop(&w->in);
    tt_stock_drop(&w->out);
    tt_free(w->fault.text.ptr);
    tt_free(w);
}

static void tt_wires_cut(void) {
    while (tt_wires) {
        tt_wire *w = tt_wires;
        tt_syncobj *home = w->home;
        int held = w->flushing + w->ending;
        home->refs++;
        w->flushing = w->ending = false;
        tt_wire_settle(w);
        while (held-- >= 0) tt_sync_release(home);
    }
}

static tt_wire *tt_wire_new(tt_syncobj *home) {
    tt_wire *w = tt_alloc(sizeof(tt_wire));
    *w = (tt_wire){.fd = -1, .limit = home->slots[0], .home = home};
    w->reader = tt_alarm(tt_wire_hear, w);
    w->writer = tt_alarm(tt_wire_flush, w);
    w->last = tt_alarm(tt_wire_last, w);
    home->extra = w;
    home->drop_extra = tt_wire_drop;
    if (!tt_wire_close_all) tt_wire_close_all = tt_wires_cut;
    return w;
}

static void tt_wire_open(tt_wire *w, int fd, bool reads, bool writes) {
    w->fd = fd;
    w->reads = reads;
    w->writes = writes;
    w->settled = true;
    w->next = tt_wires;
    if (tt_wires) tt_wires->prev = w;
    tt_wires = w;
    if (!reads) w->reader = tt_alarm(tt_wire_deserted, w);
    tt_wire_arm(w, false);
}

static void tt_wire_named(tt_wire *w, int fd) {
    struct sockaddr_storage found;
    socklen_t size = sizeof found;
    tt_sock_allow(fd, IPPROTO_TCP, TCP_NODELAY);
    if (getsockname(fd, (struct sockaddr *)&found, &size) == 0)
        w->own.port = tt_sock_address(&found, w->own.host, sizeof w->own.host);
    size = sizeof found;
    if (getpeername(fd, (struct sockaddr *)&found, &size) == 0)
        w->peer.port = tt_sock_address(&found, w->peer.host, sizeof w->peer.host);
}

static void tt_dial_won(tt_dial *d) {
    tt_wire *w = d->wire;
    int fd = d->fd;
    d->fd = -1;
    tt_wire_named(w, fd);
    tt_wire_open(w, fd, true, true);
    tt_sync_rouse(w->home, 1);
}

static void tt_dial_miss(tt_dial *d, int code, bool late) {
    tt_text t = {0};
    char head[200];
    int n = snprintf(head, sizeof head, "[Errno %d] %s", code, late ? "Connect call failed " : strerror(code));
    tt_text_put(&t, head, (size_t)n);
    if (late) tt_address_put(&t, d->at->ai_addr);
    if (d->tried++ > 0) {
        tt_text_put(&d->all, ", ", 2);
        d->same &= t.len == d->first.text.len && memcmp(t.ptr, d->first.text.ptr, t.len) == 0;
    }
    tt_fault_set(&d->first, tt_errno_kind(code), code, t.ptr, t.len);
    tt_text_put(&d->all, t.ptr, t.len);
    tt_free(t.ptr);
    if (d->fd >= 0) close(d->fd);
    d->fd = -1;
    d->at = d->at->ai_next;
}

static void tt_dial_lost(tt_dial *d) {
    tt_text t = {0};
    tt_fault *f = &d->wire->fault;
    if (d->tried > 0 && d->same) {
        tt_fault_set(f, d->first.kind, d->first.code, d->first.text.ptr, d->first.text.len);
    } else if (d->tried > 0) {
        tt_text_put(&t, "Multiple exceptions: ", 21);
        tt_text_put(&t, d->all.ptr, d->all.len);
        tt_fault_set(f, TT_O_S_ERROR, 0, t.ptr, t.len);
        tt_free(t.ptr);
    } else {
        tt_fault_set(f, TT_O_S_ERROR, 0, "getaddrinfo() returned empty list", 33);
    }
    tt_wire_settle(d->wire);
}

static void tt_dial_next(tt_dial *d) {
    while (d->at) {
        d->fd = socket(d->at->ai_family, d->at->ai_socktype, d->at->ai_protocol);
        int code = d->fd < 0 ? errno : 0;
        if (code == 0) {
            tt_sock_nonblock(d->fd);
            code = connect(d->fd, d->at->ai_addr, d->at->ai_addrlen) == 0 ? 0 : errno;
            if (code == 0) {
                tt_dial_won(d);
                return;
            }
        }
        if (d->fd >= 0 && (code == EINPROGRESS || code == EINTR)) {
            if (!tt_fd_wait(d->fd, true, &d->alarm, false)) return;
            tt_drop_raised();
        }
        tt_dial_miss(d, code, false);
    }
    tt_dial_lost(d);
}

static bool tt_dial_ready(void *frame, tt_task *self) {
    tt_dial *d = frame;
    int code = 0;
    socklen_t size = sizeof code;
    getsockopt(d->fd, SOL_SOCKET, SO_ERROR, &code, &size);
    if (code == 0) {
        tt_dial_won(d);
        return true;
    }
    tt_dial_miss(d, code, true);
    tt_dial_next(d);
    return true;
}

static void tt_dial_named(void *owner) {
    tt_dial *d = owner;
    if (d->names.job->code != 0) {
        tt_lookup_blame(&d->names, &d->wire->fault);
        tt_wire_settle(d->wire);
        return;
    }
    d->at = d->names.job->found;
    tt_dial_next(d);
}

static void tt_wire_connect(tt_sync *h, tt_str *host, uint16_t port, int line) {
    char *name = tt_host_of(host, line);
    if (tt_unwinding) return;
    tt_wire *w = tt_wire_new(h->obj);
    tt_dial *d = tt_alloc(sizeof(tt_dial));
    *d = (tt_dial){.wire = w, .fd = -1, .same = true, .names = {.ready = tt_dial_named, .owner = d}};
    d->alarm = tt_alarm(tt_dial_ready, d);
    w->dial = d;
    tt_lookup_start(&d->names, name, port, 0);
}

static void tt_wire_idle(tt_sync *h, int line) { tt_wire_new(h->obj)->reads = true; }

static bool tt_input_open;

__attribute__((constructor)) static void tt_input_look(void) { tt_input_open = fcntl(STDIN_FILENO, F_GETFD) >= 0; }

static bool tt_input_streams(void) {
    struct stat st;
    if (fstat(STDIN_FILENO, &st) != 0) return false;
    return S_ISFIFO(st.st_mode) || S_ISSOCK(st.st_mode) || S_ISCHR(st.st_mode);
}

static void tt_wire_input(tt_sync *h, int line) {
    tt_wire *w = tt_wire_of(h);
    if (!tt_input_open) {
        tt_raise(TT_ATTRIBUTE_ERROR, "'NoneType' object has no attribute 'fileno'", line);
        return;
    }
    if (!tt_input_streams()) {
        tt_raise(TT_VALUE_ERROR, "Pipe transport is for pipes/sockets only.", line);
        return;
    }
    if (w->settled) {
        tt_raise(TT_ASSERTION_ERROR, "Transport already set", line);
        return;
    }
    int fd = fcntl(STDIN_FILENO, F_DUPFD_CLOEXEC, 3);
    if (fd < 0) {
        tt_raise_os(errno, NULL, line);
        return;
    }
    tt_sock_nonblock(fd);
    tt_wire_open(w, fd, true, false);
}

static bool tt_wire_is(tt_sync *h, int64_t which, int line) {
    tt_wire *w = tt_wire_of(h);
    switch (which) {
    case TT_WIRE_EOF: return w->eof;
    case TT_WIRE_CLOSING: return w->closing;
    case TT_WIRE_LOST: return w->lost;
    case TT_WIRE_PAUSED: return w->paused;
    case TT_WIRE_READS: return w->reads;
    default: return w->settled;
    }
}

static void tt_wire_check(tt_sync *h, int line) {
    tt_wire *w = tt_wire_of(h);
    if (w->lost) tt_fault_raise(&w->fault, line);
}

static int64_t tt_wire_held(tt_sync *h, int line) { return tt_stock_len(&tt_wire_of(h)->in); }

static int64_t tt_wire_unsent(tt_sync *h, int line) { return tt_stock_len(&tt_wire_of(h)->out); }

static int64_t tt_wire_find(tt_sync *h, tt_bytes *mark, int64_t from, int line) {
    tt_stock *in = &tt_wire_of(h)->in;
    int64_t len = tt_stock_len(in);
    if (len == 0) return -1;
    tt_str held = {in->ptr + in->at, len, len};
    return tt_str_find_from(&held, mark, from);
}

static void tt_wire_resume(tt_sync *h, int line) {
    tt_wire *w = tt_wire_of(h);
    if (!w->held || w->closing || w->eof) return;
    w->held = false;
    tt_wire_arm(w, false);
}

static void tt_wire_skip(tt_sync *h, int64_t n, int line) {
    tt_wire *w = tt_wire_of(h);
    tt_stock_skip(&w->in, n);
    if (tt_stock_len(&w->in) <= w->limit) tt_wire_resume(h, line);
}

static tt_bytes tt_wire_take(tt_sync *h, int64_t n, int line) {
    tt_stock *in = &tt_wire_of(h)->in;
    int64_t len = tt_stock_len(in), most = n < len ? n : len;
    tt_bytes taken = most > 0 ? tt_bytes_new(in->ptr + in->at, most) : tt_no_str();
    if (most > 0) tt_wire_skip(h, most, line);
    return taken;
}

static void tt_wire_keep(tt_wire *w, const char *p, int64_t n) {
    bool idle = !w->flushing;
    tt_stock_put(&w->out, p, n);
    w->paused |= tt_stock_len(&w->out) > TT_WIRE_HIGH;
    if (!idle) return;
    w->flushing = true;
    w->home->refs++;
    tt_wire_arm(w, true);
}

static void tt_wire_write(tt_sync *h, tt_bytes *data, int line) {
    tt_wire *w = tt_wire_of(h);
    if (w->finished) {
        tt_raise(TT_RUNTIME_ERROR, "Cannot call write() after write_eof()", line);
        return;
    }
    if (data->len == 0 || w->gone || (w->closing && !w->reads)) return;
    ssize_t n = w->flushing ? 0 : write(w->fd, data->ptr, tt_io_most(data->len));
    int code = n < 0 ? errno : 0;
    if (code != 0 && !tt_would_block(code)) {
        tt_wire_fail(w, code);
        return;
    }
    if (n < 0) n = 0;
    if (n < data->len) tt_wire_keep(w, data->ptr + n, data->len - n);
}

static void tt_wire_end(tt_sync *h, int line) {
    tt_wire *w = tt_wire_of(h);
    if (w->closing || w->finished) return;
    if (!w->reads) {
        tt_wire_shut(w);
        return;
    }
    w->finished = true;
    if (!w->flushing) shutdown(w->fd, SHUT_WR);
}

static void tt_wire_close(tt_sync *h, int line) { tt_wire_shut(tt_wire_of(h)); }

static void tt_wire_abort(tt_sync *h, int line) { tt_wire_sever(tt_wire_of(h)); }

static tt_str tt_wire_host(tt_sync *h, bool peer, int line) {
    tt_endpoint *e = peer ? &tt_wire_of(h)->peer : &tt_wire_of(h)->own;
    return tt_outside_cstr(e->host, line);
}

static int64_t tt_wire_port(tt_sync *h, bool peer, int line) {
    return peer ? tt_wire_of(h)->peer.port : tt_wire_of(h)->own.port;
}
