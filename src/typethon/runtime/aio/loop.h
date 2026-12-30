static TT_THREAD tt_exception tt_quit_error;
static TT_THREAD int tt_quits;
static TT_THREAD void (*tt_signal_turn)(void);
static TT_THREAD void (*tt_signal_close)(void);
static TT_THREAD void (*tt_wire_close_all)(void);
static TT_THREAD void (*tt_child_turn)(void);
static TT_THREAD void (*tt_child_close_all)(void);

static void tt_task_swap_context(tt_task *task) { task->context = TT_CONTEXT_SWAP(task->context); }

static void tt_task_drop(tt_task *task) {
    if (!task->drop) return;
    tt_task *outer = tt_current;
    bool running = task->running;
    tt_task_swap_context(task);
    tt_current = task;
    task->running = true;
    tt_suspended kept = tt_close_begin();
    task->drop(task->frame);
    tt_close_end(kept);
    tt_current = outer;
    task->running = running;
    tt_task_swap_context(task);
    TT_CONTEXT_DROP(task->context);
    task->context = NULL;
}

static void tt_loop_quit(tt_exception *e) {
    if (tt_quits++) tt_drop_exception(&tt_quit_error);
    tt_quit_error = tt_copy_exception(e);
}

static void tt_task_keep_error(tt_task *task) {
    if (!tt_unwinding) return;
    task->error = tt_take();
    task->failed = true;
    tt_unwinding = false;
#ifndef TT_HOSTED
    tt_error error = task->error.error;
    if (tt_exits(error) || error == TT_KEYBOARD_INTERRUPT || TT_USER_QUIT(error)) tt_loop_quit(&task->error);
#endif
}

static void tt_task_seen(tt_task *task);
static void tt_task_unseen(tt_task *task);

static void tt_task_raise(tt_task *task) {
    if (!task->failed || tt_unwinding) return;
    tt_task_seen(task);
    tt_reraise(&task->error);
}

static void tt_task_release(tt_task *task) {
    if (!task->failed && !task->stopped) return;
    if (task->failed) tt_task_unseen(task);
    tt_drop_exception(&task->error);
    task->error = (tt_exception){0};
    task->failed = task->stopped = false;
}

static void tt_raise_cancelled(int line) { tt_raise_empty(TT_CANCELLED_ERROR, line); }

static void tt_task_raise_stopped(tt_task *task, int line) {
    if (!task || !task->stopped) {
        tt_raise_cancelled(line);
        return;
    }
    tt_reraise(&task->error);
    tt_task_release(task);
}

static void tt_tie_start(tt_tie *tie, tt_task *task) {
    *tie = (tt_tie){task, task->ties};
    task->ties = tie;
}

static void tt_tie_end(tt_tie *tie) {
    if (!tie->task) return;
    tt_tie **at = &tie->task->ties;
    while (*at != tie) at = &(*at)->outer;
    *at = tie->outer;
    *tie = (tt_tie){0};
}

static void tt_ties_forget(tt_task *task) {
    while (task->ties) tt_tie_end(task->ties);
}

static void tt_task_finish(tt_task *task, int32_t state) {
    task->state = state;
    tt_live_remove(task);
    tt_task_purge(task);
    tt_ties_forget(task);
    tt_wake_waiters(task);
}

static void tt_task_cancel_now(tt_task *task) {
    tt_task_unjoin(task);
    tt_live_remove(task);
    tt_task_purge(task);
    task->state = TT_TASK_CANCELLED;
    task->cancelling = false;
    tt_wake_waiters(task);
    tt_task_drop(task);
    tt_ties_forget(task);
}

static bool tt_gather_poll(tt_gather *g) { return g->pending == 0 || g->failed != NULL; }

static bool tt_gather_cancel(tt_gather *g) {
    if (tt_gather_poll(g)) return false;
    bool any = false;
    for (int64_t i = 0; i < g->count; i++) any |= tt_task_cancel(g->tasks[i]);
    if (any) g->cancelled = true;
    return any;
}

static void tt_task_interrupt(tt_task *task) {
    if (task->joined && tt_task_cancel(task->joined)) return;
    if (task->gathering && tt_gather_cancel(task->gathering)) return;
    tt_task_interrupt_wait(task);
    task->cancelling = true;
    if (task != tt_current && !task->gathering) tt_task_wake(task);
}

static int32_t tt_task_cancels(tt_task *task);
static int32_t tt_task_uncancel(tt_task *task);
static void tt_cancel_raise(tt_task *task, int line);

static bool tt_cancel_taken(tt_task *task) {
    bool taken = task && task->cancelling;
    if (taken) task->cancelling = false;
    return taken;
}

static bool tt_ended_cancelled(void) {
    if (!tt_unwinding || tt_raised.error != TT_CANCELLED_ERROR) return false;
    tt_drop_raised();
    return true;
}

static bool tt_uncancel(tt_task *task, int32_t before) {
    return tt_task_uncancel(task) <= before;
}

static bool tt_limit_poll(tt_sleep *limit, tt_task *task) {
    bool resumed = limit->entered;
    if (!resumed) {
        limit->entered = true;
        limit->cancels = tt_task_cancels(task);
        limit->leaked = task->leaked;
    }
    if (!limit->met && !limit->expired && tt_sleep_poll(limit, task)) {
        limit->expired = true;
        tt_task_interrupt(task);
    }
    return resumed;
}

static void tt_limit_swap(tt_sleep *limit) { limit->context = TT_CONTEXT_SWAP(limit->context); }

static void tt_limit_apart(tt_sleep *limit) {
    if (TT_PYTHON >= 312) return;
    if (!limit->apart) limit->context = TT_CONTEXT_COPY();
    limit->apart = true;
    tt_limit_swap(limit);
}

static bool tt_limit_left(tt_sleep *limit, bool done) {
    if (TT_PYTHON >= 312) return done;
    tt_limit_swap(limit);
    if (limit->met && !done) tt_task_wake(tt_current);
    limit->met = false;
    return done;
}

static void tt_limit_stopped(tt_sleep *limit, tt_task *task, int line) {
    if (TT_PYTHON >= 312) return;
    for (; task->leaked > limit->leaked; task->leaked--) tt_task_uncancel(task);
    if (tt_task_cancels(task) <= limit->cancels) return;
    if (tt_unwinding && (tt_raised.error == TT_SYSTEM_EXIT || tt_raised.error == TT_KEYBOARD_INTERRUPT)) return;
    if (tt_unwinding) tt_drop_raised();
    tt_raise_empty(TT_CANCELLED_ERROR, line);
}

static void tt_limit_raise(tt_sleep *limit, tt_task *task, int line) {
    tt_limit_stopped(limit, task, line);
    if (!limit->expired || tt_task_cancels(task) > limit->cancels) return;
    if (tt_ended_cancelled()) tt_raise_empty(TT_TIMEOUT_ERROR, line);
}

static bool tt_deadline_fire(void *frame, tt_task *self) {
    tt_deadline *d = frame;
    (void)self;
    d->expired = true;
    if (d->owner.task) tt_task_cancel(d->owner.task);
    return true;
}

static tt_deadline *tt_deadline_start(tt_sleep timer, tt_task *owner) {
    tt_deadline *d = tt_alloc(sizeof(tt_deadline));
    *d = (tt_deadline){.timer = timer, .cancels = tt_task_cancels(owner)};
    d->alarm = (tt_task){.poll = tt_deadline_fire, .frame = d, .state = TT_TASK_WAITING, .alarm = true};
    tt_tie_start(&d->owner, owner);
    if (d->timer.due != TT_PAUSED) tt_sleep_poll(&d->timer, &d->alarm);
    return d;
}

static bool tt_deadline_end(tt_deadline *d) {
    bool converts = d->owner.task && d->expired && tt_uncancel(d->owner.task, d->cancels);
    tt_tie_end(&d->owner);
    tt_sleep_cancel(&d->timer);
    if (d->alarm.state == TT_TASK_READY) tt_ready_discard(&d->alarm, 1);
    tt_free(d);
    return converts;
}

static void tt_task_step(tt_task *task) {
    if (task->alarm) {
        task->state = TT_TASK_WAITING;
        task->poll(task->frame, task);
        return;
    }
    if (task->cancelling && !task->started) {
        tt_task_cancel_now(task);
        return;
    }
    tt_task *outer = tt_current;
    tt_task_swap_context(task);
    tt_current = task;
    task->started = task->running = true;
    task->state = TT_TASK_WAITING;
    bool done = task->poll(task->frame, task);
    tt_current = outer;
    task->running = false;
    tt_task_swap_context(task);
    if (!done) {
        if (tt_cancel_taken(task)) tt_task_interrupt(task);
        return;
    }
    TT_CONTEXT_DROP(task->context);
    task->context = NULL;
    tt_task_unjoin(task);
    if (task->state == TT_TASK_READY) tt_ready_discard(task, 1);
    task->stopped = task->cooperative && tt_unwinding && tt_raised.error == TT_CANCELLED_ERROR;
    if (task->stopped) {
        task->error = tt_take();
        tt_unwinding = false;
    }
    bool cancelled = task->stopped || tt_ended_cancelled() || (task->cancelling && !tt_unwinding);
    tt_task_keep_error(task);
    tt_task_finish(task, cancelled ? TT_TASK_CANCELLED : TT_TASK_DONE);
}

static bool tt_gather_done(void *frame, tt_task *self) {
    tt_gather *g = frame;
    tt_task *child = g->tasks[self - g->callbacks];
    g->pending--;
    bool bad = child->failed || child->state == TT_TASK_CANCELLED;
    if (child->failed) tt_task_seen(child);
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

static bool tt_loop_pipe(void) {
    if (pipe(tt_wake.pipe) < 0) return false;
    for (int k = 0; k < 2; k++) {
        int flags = fcntl(tt_wake.pipe[k], F_GETFL);
        fcntl(tt_wake.pipe[k], F_SETFL, flags | O_NONBLOCK);
        fcntl(tt_wake.pipe[k], F_SETFD, FD_CLOEXEC);
    }
    return true;
}

#ifdef TT_MODULE
static TT_THREAD long tt_wakes_before;
static TT_THREAD bool tt_wakes_us;

static bool tt_signals_wake(long fd, long *before) {
    tt_call kept = tt_call_aside();
    PyObject *signals = PyImport_ImportModule("signal");
    PyObject *was = signals ? PyObject_CallMethod(signals, "set_wakeup_fd", "l", fd) : NULL;
    if (was) *before = PyLong_AsLong(was);
    else PyErr_Clear();
    bool done = was != NULL;
    Py_XDECREF(was);
    Py_XDECREF(signals);
    tt_call_back(kept);
    return done;
}

static void tt_loop_signals_on(void) { tt_wakes_us = tt_signals_wake(tt_wake.pipe[1], &tt_wakes_before); }

static void tt_loop_signals_off(void) {
    long ours = -1;
    if (tt_wakes_us) tt_signals_wake(tt_wakes_before, &ours);
}

static void tt_loop_heard(void) {
    if (!tt_py_signalled()) return;
    tt_unwinding = false;
    tt_exception e = tt_take();
    if (e.error == TT_KEYBOARD_INTERRUPT) tt_stop_received(SIGINT);
    else tt_loop_quit(&e);
    tt_drop_exception(&e);
}
#else
static volatile sig_atomic_t tt_signalled;
static struct sigaction tt_old_int;
static struct sigaction tt_old_term;

static void tt_on_stop_signal(int sig) {
    int saved = errno;
    tt_signalled = sig;
    tt_wake_poke(&tt_wake);
    errno = saved;
}

static bool tt_signal_kept(int sig) { return ((tt_signals_kept >> (sig - 1)) & 1) != 0; }

static void tt_loop_signal_on(int sig, struct sigaction *old) {
    struct sigaction stop = {.sa_handler = tt_on_stop_signal};
    sigemptyset(&stop.sa_mask);
    if (!tt_signal_kept(sig)) sigaction(sig, &stop, old);
}

static void tt_loop_signal_off(int sig, struct sigaction *old) {
    if (!tt_signal_kept(sig)) sigaction(sig, old, NULL);
}

static void tt_loop_signals_on(void) {
    tt_signalled = 0;
    tt_loop_signal_on(SIGINT, &tt_old_int);
    tt_loop_signal_on(SIGTERM, &tt_old_term);
}

static void tt_loop_signals_off(void) {
    tt_loop_signal_off(SIGINT, &tt_old_int);
    tt_loop_signal_off(SIGTERM, &tt_old_term);
}

static void tt_loop_heard(void) {
    int sig = tt_signalled;
    if (!sig) return;
    tt_signalled = 0;
    tt_stop_received(sig);
}
#endif

static void tt_loop_close_fds(void) {
    for (int k = 0; k < 2; k++) {
        if (tt_wake.pipe[k] >= 0) close(tt_wake.pipe[k]);
        tt_wake.pipe[k] = -1;
    }
    if (tt_poller >= 0) close(tt_poller);
    tt_poller = -1;
}

static bool tt_loop_open(void) {
    tt_stop_count = tt_stop_signal = 0;
    tt_closing = false;
    tt_quits = 0;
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
    tt_timer_len = tt_timer_cap = tt_watching = tt_watch_cap = tt_stop_len = tt_stop_cap = 0;
}

static void tt_loop_shut(void) {
    if (tt_child_close_all) tt_child_close_all();
    if (tt_wire_close_all) tt_wire_close_all();
    if (tt_signal_close) tt_signal_close();
    tt_pool_stop();
    tt_loop_free();
}

static void tt_loop_close(void) {
    tt_closing = true;
    tt_ready_head = tt_ready_tail = NULL;
    tt_ready_len = 0;
    while (tt_live_head) tt_task_cancel_now(tt_live_head);
    tt_loop_shut();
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
    do n = read(tt_wake.pipe[0], buf, sizeof buf);
    while (n > 0);
}

static void tt_loop_turned(int64_t n) {
    for (int64_t i = 0; i < n; i++) {
        if (tt_native_fd(i) != tt_wake.pipe[0]) continue;
        tt_wake_drain();
        break;
    }
    if (tt_signal_turn) tt_signal_turn();
    if (tt_child_turn) tt_child_turn();
}

static int64_t tt_loop_wait(void) {
    int64_t wait = tt_loop_timeout();
    bool nothing = wait == 0 && tt_watching == 0 && !tt_wake.poked;
    tt_wake.poked = false;
    int64_t n = nothing ? TT_WAITED(0) : tt_poll_wait(wait);
    if (n < 0) {
        if (errno != EINTR) {
            tt_loop_oserror(errno);
            tt_stop_count = 3;
        }
        n = 0;
    }
    tt_loop_turned(n);
    tt_loop_heard();
    return n;
}

#define TT_END_TURNS 6

static void tt_loop_iteration(void) {
    int64_t events = tt_loop_wait();
    if (tt_unwinding) return;
    int64_t end = tt_timer_len > 0 ? tt_loop_now() + 1 : 0;
    int quits = tt_quits;
    for (int64_t todo = tt_ready_len; todo > 0 && tt_ready_head && tt_quits == quits; todo--) {
        tt_task_step(tt_ready_pop());
    }
    if (tt_jobs_out) tt_jobs_reap();
    for (int64_t i = 0; i < events; i++) tt_poll_dispatch(i);
    tt_timers_run(end);
}

static bool tt_loop_goes(int quits) { return !tt_unwinding && !tt_stop_hard() && tt_quits == quits; }

static void tt_loop_turns(int turns, int quits) {
    while (turns-- > 0 && tt_ready_len > 0 && tt_loop_goes(quits)) tt_loop_iteration();
}

static bool tt_loop_ending(void) {
    tt_task *task = tt_live_head;
    while (task && !task->ending) task = task->live_next;
    return task != NULL;
}

static void tt_loop_cancel_all(void) {
    int quits = tt_quits;
    for (tt_task *task = tt_live_head; task; task = task->live_next) {
        if (!task->cooperative) continue;
        task->ending = true;
        tt_task_cancel(task);
    }
    while (tt_loop_ending() && tt_loop_goes(quits)) tt_loop_iteration();
    tt_loop_turns(TT_END_TURNS, quits);
}

static void tt_loop_raise(tt_task *main) {
    if (tt_quits) {
        tt_reraise(&tt_quit_error);
        tt_drop_exception(&tt_quit_error);
        tt_quits = 0;
    }
    if (!main->failed) return;
    tt_task_seen(main);
    tt_task_raise(main);
    tt_task_release(main);
}

static void tt_loop_run(tt_task *main) {
    if (!tt_loop_open()) {
        main->state = TT_TASK_CANCELLED;
        tt_task_drop(main);
        return;
    }
    tt_main = main;
    tt_task_spawn(main);
    while (!tt_task_finished(main) && tt_loop_goes(0)) tt_loop_iteration();
    tt_loop_turns(1, 0);
    if (!tt_unwinding) tt_loop_cancel_all();
    tt_loop_close();
    tt_main = NULL;
    tt_loop_raise(main);
}
