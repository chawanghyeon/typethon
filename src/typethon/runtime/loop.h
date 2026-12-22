static void tt_task_drop(tt_task *task) {
    if (!task->drop) return;
    tt_suspended kept = tt_close_begin();
    task->drop(task->frame);
    tt_close_end(kept);
}

static void tt_task_keep_error(tt_task *task) {
    if (!tt_unwinding) return;
    task->error = tt_take();
    task->failed = true;
    tt_unwinding = false;
}

static void tt_task_raise(tt_task *task) {
    if (!task->failed || tt_unwinding) return;
    tt_raise_str(task->error.error, task->error.text, task->error.line);
    tt_raised.key = task->error.key;
    tt_raised.key_int = task->error.key_int;
    if (task->error.key_str.ptr) tt_keep(&tt_raised.key_str, task->error.key_str, task->error.line);
}

static void tt_task_release(tt_task *task) {
    tt_drop_exception(&task->error);
    task->error = (tt_exception){0};
    task->failed = false;
}

static void tt_task_finish(tt_task *task, int32_t state) {
    task->state = state;
    tt_live_remove(task);
    tt_task_purge(task);
    tt_jobs_forget(task);
    tt_wake_waiters(task);
}

static void tt_task_cancel_now(tt_task *task) {
    tt_task_unjoin(task);
    tt_live_remove(task);
    tt_task_purge(task);
    tt_jobs_forget(task);
    task->state = TT_TASK_CANCELLED;
    task->cancelling = false;
    tt_wake_waiters(task);
    tt_task_drop(task);
}

static bool tt_gather_cancel(tt_gather *g) {
    bool any = false;
    for (int64_t i = 0; i < g->count; i++) any |= tt_task_cancel(g->tasks[i]);
    return any;
}

static bool tt_task_cancel(tt_task *task) {
    if (tt_task_finished(task)) return false;
    if (!task->cooperative && task->cancelling) return true;
    if (!task->cooperative) task->cancelling = true;
    if (task->joined && tt_task_cancel(task->joined)) return true;
    if (task->gathering && tt_gather_cancel(task->gathering)) return true;
    tt_task_interrupt_wait(task);
    task->cancelling = true;
    if (task != tt_current) tt_task_wake(task);
    return true;
}

static bool tt_cancel_taken(tt_task *task) {
    bool taken = task->cancelling;
    task->cancelling = false;
    return taken;
}

static bool tt_ended_cancelled(void) {
    if (!tt_unwinding || tt_raised.error != TT_CANCELLED_ERROR) return false;
    tt_exception gone = tt_take();
    tt_drop_exception(&gone);
    tt_unwinding = false;
    return true;
}

static bool tt_limit_reached(tt_sleep *limit, tt_task *task) {
    if (limit->expired || !tt_sleep_poll(limit, task)) return false;
    limit->expired = true;
    return true;
}

static void tt_limit_interrupt(tt_task *task) {
    if (task->joined && tt_task_cancel(task->joined)) return;
    if (task->gathering && tt_gather_cancel(task->gathering)) return;
    tt_task_interrupt_wait(task);
    task->cancelling = true;
}

static void tt_limit_raise(tt_sleep *limit, int line) {
    if (limit->expired && tt_ended_cancelled()) tt_raise(TT_TIMEOUT_ERROR, "", line);
}

static void (*tt_limits_hook)(tt_task *);

static void tt_task_step(tt_task *task) {
    if (task->limits) tt_limits_hook(task);
    if (task->cancelling && !(task->cooperative && task->started)) {
        tt_task_unjoin(task);
        tt_task_cancel_now(task);
        return;
    }
    tt_task *outer = tt_current;
    tt_current = task;
    task->started = true;
    task->state = TT_TASK_WAITING;
    bool done = task->poll(task->frame, task);
    tt_current = outer;
    if (!done) {
        if (task->cancelling) tt_task_wake(task);
        return;
    }
    tt_task_unjoin(task);
    if (task->state == TT_TASK_READY) tt_ready_discard(task, 1);
    bool cancelled = task->cooperative && tt_ended_cancelled();
    tt_task_keep_error(task);
    tt_task_finish(task, cancelled ? TT_TASK_CANCELLED : TT_TASK_DONE);
}

static bool tt_gather_done(void *frame, tt_task *self) {
    tt_gather *g = frame;
    tt_task *child = g->tasks[self - g->callbacks];
    g->pending--;
    bool bad = child->failed || child->state == TT_TASK_CANCELLED;
    if (bad && !g->exceptions && !g->failed) g->failed = child;
    if (g->pending == 0 || g->failed == child) tt_task_wake(g->waiter);
    return true;
}

static void tt_gather_start(tt_gather *g, tt_task **tasks, int64_t count, tt_task *waiter, bool exceptions, bool spawn) {
    *g = (tt_gather){.tasks = tasks, .waiter = waiter, .count = count, .pending = count, .exceptions = exceptions};
    g->callbacks = count ? tt_alloc((size_t)tt_size(0, count, sizeof(tt_task))) : NULL;
    for (int64_t i = 0; i < count; i++) {
        if (spawn) tt_task_spawn(tasks[i]);
    }
    for (int64_t i = 0; i < count; i++) {
        tt_task *callback = &g->callbacks[i];
        *callback = (tt_task){.poll = tt_gather_done, .frame = g, .state = TT_TASK_WAITING};
        if (tt_task_join(tasks[i], callback)) tt_task_wake(callback);
    }
}

static bool tt_gather_poll(tt_gather *g) { return g->pending == 0 || g->failed != NULL; }

static void tt_gather_release(tt_gather *g, bool cancel_children) {
    for (int64_t i = 0; i < g->count; i++) tt_task_unjoin(&g->callbacks[i]);
    tt_ready_discard(g->callbacks, g->count);
    if (cancel_children) {
        for (int64_t i = 0; i < g->count; i++) tt_task_cancel(g->tasks[i]);
    }
    tt_free(g->callbacks);
    g->callbacks = NULL;
    g->count = 0;
}

static void tt_on_stop_signal(int sig) {
    int saved = errno;
    tt_signalled = sig;
    tt_wake_poke();
    errno = saved;
}

static bool tt_loop_pipe(void) {
    if (pipe(tt_wake_pipe) < 0) return false;
    for (int k = 0; k < 2; k++) {
        int flags = fcntl(tt_wake_pipe[k], F_GETFL);
        fcntl(tt_wake_pipe[k], F_SETFL, flags | O_NONBLOCK);
        fcntl(tt_wake_pipe[k], F_SETFD, FD_CLOEXEC);
    }
    return true;
}

static void tt_loop_signals_on(void) {
    struct sigaction stop = {.sa_handler = tt_on_stop_signal};
    struct sigaction ignore = {.sa_handler = SIG_IGN};
    sigemptyset(&stop.sa_mask);
    sigemptyset(&ignore.sa_mask);
    sigaction(SIGINT, &stop, &tt_old_int);
    sigaction(SIGTERM, &stop, &tt_old_term);
    sigaction(SIGPIPE, &ignore, &tt_old_pipe);
}

static void tt_loop_signals_off(void) {
    sigaction(SIGINT, &tt_old_int, NULL);
    sigaction(SIGTERM, &tt_old_term, NULL);
    sigaction(SIGPIPE, &tt_old_pipe, NULL);
}

static void tt_loop_close_fds(void) {
    for (int k = 0; k < 2; k++) {
        if (tt_wake_pipe[k] >= 0) close(tt_wake_pipe[k]);
        tt_wake_pipe[k] = -1;
    }
    if (tt_poller >= 0) close(tt_poller);
    tt_poller = -1;
}

static bool tt_loop_open(void) {
    tt_stop_count = tt_stop_signal = 0;
    tt_stop_graceful = tt_closing = false;
    tt_signalled = 0;
    if (!tt_poller_open() || !tt_loop_pipe() || !tt_poller_add_wake()) {
        tt_loop_oserror(errno);
        tt_loop_close_fds();
        return false;
    }
    tt_loop_signals_on();
    tt_loop_active = true;
    return true;
}

static void tt_loop_free(void) {
    tt_free(tt_timers);
    tt_free(tt_watches);
    tt_free(tt_stops);
    tt_timers = NULL;
    tt_watches = NULL;
    tt_stops = NULL;
    tt_timer_len = tt_timer_cap = tt_watch_cap = tt_stop_len = tt_stop_cap = 0;
}

static void tt_loop_close(void) {
    tt_closing = true;
    tt_ready_head = tt_ready_tail = NULL;
    tt_ready_len = 0;
    while (tt_live_head) tt_task_cancel_now(tt_live_head);
    tt_pool_stop();
    tt_loop_free();
    tt_loop_signals_off();
    tt_loop_close_fds();
    tt_loop_active = false;
    tt_closing = false;
}

static int64_t tt_loop_timeout(void) {
    if (tt_ready_len > 0) return 0;
    if (tt_timer_len == 0) return -1;
    int64_t wait = tt_timers[0].due - tt_loop_now();
    return wait < 0 ? 0 : wait > TT_MAX_WAIT_NS ? TT_MAX_WAIT_NS : wait;
}

static void tt_wake_drain(void) {
    char buf[64];
    ssize_t n;
    do n = read(tt_wake_pipe[0], buf, sizeof buf);
    while (n > 0);
}

static int64_t tt_loop_wait(void) {
    int64_t n = tt_poll_wait(tt_loop_timeout());
    if (n < 0) {
        if (errno != EINTR) {
            tt_loop_oserror(errno);
            tt_stop_count = 2;
        }
        n = 0;
    }
    for (int64_t i = 0; i < n; i++) {
        if (tt_native_fd(i) != tt_wake_pipe[0]) continue;
        tt_wake_drain();
        break;
    }
    if (tt_signalled) {
        tt_stop_signal = tt_signalled;
        tt_signalled = 0;
        tt_stop_request();
    }
    return n;
}

static void tt_loop_iteration(void) {
    int64_t events = tt_loop_wait();
    if (tt_unwinding) return;
    int64_t end = tt_loop_now() + 1;
    for (int64_t todo = tt_ready_len; todo > 0 && tt_ready_head; todo--) tt_task_step(tt_ready_pop());
    if (tt_jobs_all) tt_jobs_reap();
    for (int64_t i = 0; i < events; i++) tt_poll_dispatch(i);
    while (tt_timer_len > 0 && tt_timers[0].due < end) tt_timer_fire();
}

static bool tt_loop_live(bool cancel) {
    bool any = false;
    for (tt_task *task = tt_live_head; task; task = task->live_next) {
        any |= task->cooperative;
        if (cancel && task->cooperative) tt_task_cancel(task);
    }
    return any;
}

static void tt_loop_cancel_all(void) {
    tt_loop_live(true);
    while (tt_loop_live(false) && !tt_unwinding && !tt_stop_hard()) tt_loop_iteration();
}

static void tt_loop_run(tt_task *main) {
    if (!tt_loop_open()) {
        main->state = TT_TASK_CANCELLED;
        tt_task_drop(main);
        return;
    }
    tt_task_spawn(main);
    while (!tt_task_finished(main) && !tt_unwinding && !tt_stop_hard()) tt_loop_iteration();
    if (!tt_unwinding) tt_loop_cancel_all();
    tt_loop_close();
    if (!main->failed) return;
    tt_task_raise(main);
    tt_task_release(main);
}
