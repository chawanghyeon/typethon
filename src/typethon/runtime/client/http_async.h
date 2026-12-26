typedef struct {
    tt_sleep timer;
    tt_job *job;
    tt_task *waiter;
    bool started;
    int fd;
} tt_net_wake;

static tt_net_wake *tt_net_wake_of(tt_net_req *r) {
    if (r->extra == NULL) {
        tt_net_wake *w = tt_alloc(sizeof(tt_net_wake));
        memset(w, 0, sizeof *w);
        w->fd = -1;
        r->extra = w;
    }
    return r->extra;
}

static bool tt_net_looked(tt_net_req *r, tt_net_wake *w, tt_task *task) {
    const tt_net_url *to = tt_net_next_host(r);
    if (w->job == NULL) {
        w->job = tt_job_new(to->host, to->port, 0);
        if (!tt_job_send(w->job, task)) return true;
    }
    if (w->job->task != NULL) return false;
    r->addrs = w->job->found;
    r->gai = w->job->code;
    r->resolved = true;
    w->job->found = NULL;
    tt_job_leave(w->job);
    w->job = NULL;
    return true;
}

static bool tt_net_late(tt_net_req *r, tt_net_wake *w, tt_task *task) {
    double most = tt_net_patient(r);
    if (most >= 0 && (r->progressed || !w->started)) {
        tt_sleep_cancel(&w->timer);
        tt_sleep_start(&w->timer, most);
        w->started = true;
    }
    bool late = most >= 0 && tt_sleep_poll(&w->timer, task);
    if (late) tt_net_expired(r);
    return late;
}

static bool tt_net_ready(tt_net_req *r, tt_net_wake *w, int want, tt_task *task) {
    if (tt_net_late(r, w, task)) return true;
    w->fd = tt_net_fd(r);
    return tt_fd_wait(w->fd, want == TT_NET_WRITE, task, true);
}

static bool tt_poll_Anet(tt_Anet *f, tt_task *task) {
    tt_net_req *r = tt_net_of(f->req);
    tt_net_wake *w = tt_net_wake_of(r);
    r->async = true;
    w->waiter = task;
    for (;;) {
        r->progressed = false;
        int want = tt_net_advance(r);
        if (want == TT_NET_DONE || tt_unwinding) return true;
        if (want == TT_NET_DNS) {
            if (!tt_net_looked(r, w, task)) return tt_net_late(r, w, task);
            if (tt_unwinding) return true;
            continue;
        }
        if (!tt_net_ready(r, w, want, task)) return false;
        if (tt_unwinding) return true;
    }
}

static void tt_drop_Anet(tt_Anet *f) {
    tt_net_req *r = tt_net_of(f->req);
    tt_net_wake *w = r->extra;
    if (w == NULL) return;
    tt_sleep_cancel(&w->timer);
    if (w->fd >= 0) {
        tt_fd_cancel(w->fd, false, w->waiter);
        tt_fd_cancel(w->fd, true, w->waiter);
    }
    tt_job_leave(w->job);
    w->job = NULL;
}

static tt_Anet tt_net_wait(int64_t handle, int line) {
    (void)line;
    return (tt_Anet){handle};
}
