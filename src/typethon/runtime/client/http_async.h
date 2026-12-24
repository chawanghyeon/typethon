typedef struct {
    tt_sleep timer;
    tt_job job;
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

static void tt_net_lookup_job(void *arg) { tt_net_lookup(arg); }

static bool tt_net_ready(tt_net_req *r, tt_net_wake *w, int want, tt_task *task) {
    bool writing = want == TT_NET_WRITE;
    double most = tt_net_patient(r);
    if (most >= 0 && (r->progressed || !w->started)) {
        tt_sleep_cancel(&w->timer);
        tt_sleep_start(&w->timer, most);
        w->started = true;
    }
    if (most >= 0 && tt_sleep_poll(&w->timer, task)) {
        tt_net_expired(r);
        return true;
    }
    w->fd = tt_net_fd(r);
    return tt_fd_wait(w->fd, writing, task, true);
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
            if (w->job.state == TT_JOB_REAPED) memset(&w->job, 0, sizeof w->job);
            if (!tt_job_poll(&w->job, tt_net_lookup_job, r, task)) return false;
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
    if (w->job.state != TT_JOB_NEW) tt_jobs_forget(w->waiter);
}

static tt_Anet tt_net_wait(int64_t handle, int line) {
    (void)line;
    return (tt_Anet){handle};
}
