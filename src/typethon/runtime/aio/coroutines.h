enum { TT_FRAME_DONE = -1, TT_FRAME_TAKEN = -2, TT_FRAME_FAILED = -3 };

typedef struct {
    int64_t handle;
} tt_Awebsocket;

typedef struct {
    void *conn, *request;
    int line, kind, failed;
    bool started;
} tt_Astream;

typedef struct {
    int64_t req;
} tt_Anet;

typedef struct tt_handle tt_handle;
struct tt_handle {
    tt_task task;
    int32_t refs;
    bool claimed, listed, prepared;
    void *result;
    void (*drop)(void *);
    tt_handle *prev, *next;
    void *owner;
    void (*leave)(void *);
    _Alignas(max_align_t) char frame[];
};

typedef tt_handle *tt_Task;
typedef tt_handle *tt_Acall;
typedef tt_sleep tt_Asleep;
typedef struct {
    tt_handle *job;
} tt_Ajoin;
typedef struct {
    tt_gather g;
    tt_handle **jobs;
    tt_task **tasks;
    int64_t n;
    int state;
} tt_Agather;

static TT_THREAD tt_handle *tt_handles;
static TT_THREAD int64_t tt_handle_count, tt_handle_limit = 64;

static void tt_handle_apart(tt_handle *h) {
    if (!h->listed) return;
    if (h->prev) h->prev->next = h->next;
    else tt_handles = h->next;
    if (h->next) h->next->prev = h->prev;
    h->listed = false;
    tt_handle_count--;
}

static void tt_handle_end(tt_handle *h) {
    h->drop(h->frame);
    void (*leave)(void *) = h->leave;
    h->leave = NULL;
    if (leave) leave(h->owner);
}

static void tt_handle_free(tt_handle *h) {
    tt_handle_apart(h);
    tt_task_release(&h->task);
    tt_handle_end(h);
    TT_CONTEXT_DROP(h->task.context);
    tt_free(h);
}

static void tt_handle_settle(tt_handle *h) {
    if (h->refs > 0 || (!h->prepared && (!tt_task_finished(&h->task) || h->task.running))) return;
    tt_handle_free(h);
}

static void tt_handles_sweep(void) {
    tt_handle *h = tt_handles;
    while (h) {
        tt_handle *after = h->next;
        if (after) after->refs++;
        tt_handle_settle(h);
        if (after) after->refs--;
        h = after;
    }
    tt_handle_limit = 2 * tt_handle_count + 64;
}

static void tt_handles_leave(void) {
    tt_handles_sweep();
#ifdef TT_MODULE
    while (tt_handles) tt_handle_apart(tt_handles);
#endif
}

static void tt_handles_free_all(void) {
    for (tt_handle *h = tt_handles; h; h = h->next) h->refs++;
    for (tt_handle *h = tt_handles; h; h = h->next) tt_handle_end(h);
    while (tt_handles) tt_handle_free(tt_handles);
    tt_handle_limit = 64;
}

static tt_handle *tt_handle_new(size_t size, bool (*poll)(void *, tt_task *), void (*drop)(void *)) {
    if (tt_handle_count >= tt_handle_limit) tt_handles_sweep();
    tt_handle *h = tt_alloc((size_t)tt_size(sizeof(tt_handle), 1, (int64_t)size));
    h->refs = 1;
    h->claimed = h->prepared = false;
    h->listed = true;
    h->result = NULL;
    h->drop = drop;
    h->prev = NULL;
    h->owner = NULL;
    h->leave = NULL;
    h->next = tt_handles;
    if (tt_handles) tt_handles->prev = h;
    tt_handles = h;
    tt_handle_count++;
    h->task = (tt_task){.poll = poll, .drop = drop, .frame = h->frame, .cooperative = true};
    return h;
}

static tt_Task tt_copy_Task(tt_Task *p) {
    (*p)->refs++;
    return *p;
}

static void tt_drop_Task(tt_Task *p) {
    tt_handle *h = *p;
    if (!h) return;
    *p = NULL;
    h->refs--;
    tt_handle_settle(h);
}

static bool tt_job_claim(tt_handle *h) {
    if (h->claimed) {
        tt_raise(TT_RUNTIME_ERROR, "the result of this task was already taken by another await", 0);
        return false;
    }
    h->claimed = true;
    *(int32_t *)h->frame = TT_FRAME_TAKEN;
    return true;
}

static bool tt_jobs_claim(tt_handle **jobs, int64_t n) {
    int64_t taken = 0;
    while (taken < n && tt_job_claim(jobs[taken])) taken++;
    if (taken == n) return true;
    while (taken-- > 0) {
        jobs[taken]->claimed = false;
        *(int32_t *)jobs[taken]->frame = TT_FRAME_DONE;
    }
    return false;
}

static bool tt_eq_Task(tt_Task *a, tt_Task *b) { return *a == *b; }

static bool tt_task_cancel_call(tt_Task *p) { return tt_task_cancel(&(*p)->task); }

static bool tt_task_done_call(tt_Task *p) { return tt_task_finished(&(*p)->task); }

static bool tt_task_cancelled_call(tt_Task *p) { return (*p)->task.state == TT_TASK_CANCELLED; }

static bool tt_task_settled(tt_Task *p, int line) {
    tt_task *task = &(*p)->task;
    if (!tt_task_finished(task)) tt_raise(TT_EXCEPTION, "Result is not set.", line);
    else if (task->state == TT_TASK_CANCELLED) tt_task_raise_stopped(task, line);
    return !tt_unwinding;
}

static bool tt_task_ended(tt_Task *p, int line) {
    if (!tt_task_settled(p, line)) return false;
    tt_task_raise(&(*p)->task);
    return !tt_unwinding;
}

static bool tt_poll_Acall(tt_Acall *f, tt_task *task) { return (*f)->task.poll((*f)->frame, task); }

static void tt_drop_Acall(tt_Acall *f) {
    tt_handle *h = *f;
    if (!h) return;
    *f = NULL;
    h->drop(h->frame);
    if (--h->refs == 0) tt_handle_free(h);
}

static tt_Task tt_spawn_Acall(tt_Acall h) {
    tt_task_spawn(&h->task);
    return h;
}

static tt_Task tt_prepare_Acall(tt_Acall h) {
    h->prepared = true;
    return h;
}

static void tt_handle_start(tt_handle *h) {
    if (!h->prepared) return;
    h->prepared = false;
    tt_task_spawn(&h->task);
}

static tt_Asleep tt_sleep_new(double seconds, int line) {
    tt_Asleep s;
    if (TT_PYTHON >= 313 && isnan(seconds)) tt_raise(TT_VALUE_ERROR, "Invalid delay: NaN (not a number)", line);
    tt_sleep_start(&s, seconds);
    return s;
}

static bool tt_poll_Asleep(tt_Asleep *s, tt_task *task) { return tt_sleep_poll(s, task); }

static void tt_drop_Asleep(tt_Asleep *s) { tt_sleep_cancel(s); }

static tt_Ajoin tt_join_new(tt_Task *t) {
    (*t)->refs++;
    return (tt_Ajoin){*t};
}

static bool tt_poll_Ajoin(tt_Ajoin *j, tt_task *task) {
    tt_task *target = &j->job->task;
    if (!tt_task_join(target, task)) return false;
    if (tt_unwinding) return true;
    if (target->state == TT_TASK_CANCELLED) tt_task_raise_stopped(target, 0);
    else tt_task_raise(target);
    return true;
}

static void tt_join_limit(tt_Ajoin *j, tt_sleep *limit, tt_task *task) {
    if (limit->due != 0 || limit->expired) return;
    if (tt_task_finished(&j->job->task)) {
        tt_sleep_start(limit, 1e9);
        return;
    }
    limit->entered = limit->expired = true;
    limit->cancels = task->cancels++;
    tt_task_cancel(&j->job->task);
}

static bool tt_limit_turns(tt_sleep *limit, tt_task *task, int64_t turns) {
    if (limit->slot == turns || task->cancelling) return false;
    limit->slot++;
    tt_task_wake(task);
    return true;
}

static void tt_drop_Ajoin(tt_Ajoin *j) {
    if (!j->job) return;
    tt_task_cancel(&j->job->task);
    tt_drop_Task(&j->job);
}

static tt_Agather tt_gather_new(tt_Task *handles, int64_t n) {
    tt_Agather a = {0};
    a.jobs = tt_alloc((size_t)tt_size(0, n, sizeof(tt_handle *)));
    a.tasks = tt_alloc((size_t)tt_size(0, n, sizeof(tt_task *)));
    a.n = n;
    for (int64_t i = 0; i < n; i++) {
        tt_handle_start(handles[i]);
        a.jobs[i] = handles[i];
        a.tasks[i] = &handles[i]->task;
    }
    return a;
}

static tt_Agather tt_gather_copy(tt_Task *items, int64_t n) {
    tt_Agather a = tt_gather_new(items, n);
    for (int64_t i = 0; i < n; i++) items[i]->refs++;
    return a;
}

static bool tt_poll_Agather(tt_Agather *a, tt_task *task) {
    if (a->state == 0) {
        tt_gather_start(&a->g, a->tasks, a->n, task, false, false);
        a->state = 1;
    }
    task->gathering = tt_gather_poll(&a->g) ? NULL : &a->g;
    if (task->gathering) return false;
    tt_gather_release(&a->g, false);
    a->state = 2;
    tt_task *bad = a->g.failed;
    if (bad ? bad->state == TT_TASK_CANCELLED : a->g.cancelled) tt_task_raise_stopped(bad, 0);
    else if (bad) tt_task_raise(bad);
    return true;
}

static void tt_drop_Agather(tt_Agather *a) {
    if (!a->jobs) return;
    if (a->state == 1) {
        a->g.waiter->gathering = NULL;
        tt_gather_release(&a->g, true);
    }
    for (int64_t i = 0; i < a->n && a->state == 0; i++) tt_task_cancel(a->tasks[i]);
    for (int64_t i = 0; i < a->n; i++) tt_drop_Task(&a->jobs[i]);
    tt_free(a->jobs);
    tt_free(a->tasks);
    a->jobs = NULL;
    a->tasks = NULL;
    a->state = 2;
}

typedef bool (*tt_frame_step)(void *, tt_task *, bool);

typedef struct {
    void *g;
    tt_frame_step step;
} tt_Aanext;

typedef struct {
    void *g;
    tt_frame_step step;
    void (*abandon)(void *);
    int32_t yields;
    bool begun;
} tt_Aaclose;

typedef struct {
    void *g;
    tt_frame_step step;
    void (*dispose)(void *);
    int32_t hops;
} tt_closer;

static bool tt_poll_Aanext(tt_Aanext *f, tt_task *task) {
    int32_t *state = f->g;
    if (*state < 0) {
        tt_raise_empty(TT_STOP_ASYNC_ITERATION, 0);
        return true;
    }
    if (!f->step(f->g, task, false)) return false;
    if (!tt_unwinding && *state < 0) tt_raise_empty(TT_STOP_ASYNC_ITERATION, 0);
    return true;
}

static void tt_async_exit_end(void) {
    tt_generator_exit_end("async generator ignored GeneratorExit");
}

static void tt_drop_Aanext(tt_Aanext *f) { (void)f; }

static bool tt_poll_Aaclose(tt_Aaclose *f, tt_task *task) {
    int32_t *state = f->g;
    bool first = !f->begun;
    if (first) {
        f->begun = true;
        if (*state == 0) {
            f->abandon(f->g);
            return true;
        }
        if (*state < 0) return true;
        if (*state > f->yields) {
            tt_raise(TT_RUNTIME_ERROR, "aclose(): asynchronous generator is already running", 0);
            return true;
        }
        tt_close_begin();
    }
    if (!f->step(f->g, task, first)) {
        tt_unwinding = false;
        return false;
    }
    tt_async_exit_end();
    return true;
}

static void tt_drop_Aaclose(tt_Aaclose *f) { (void)f; }

static bool tt_closer_poll(void *frame, tt_task *task) {
    tt_closer *c = frame;
    if (c->hops == 0) {
        c->hops = 1;
        tt_task_wake(task);
        return false;
    }
    bool first = c->hops == 1;
    if (first) {
        c->hops = 2;
        tt_cancel_taken(task);
        tt_close_begin();
    }
    if (!c->step(c->g, task, first)) {
        tt_unwinding = false;
        return false;
    }
    tt_async_exit_end();
    c->dispose(c->g);
    c->g = NULL;
    return true;
}

static void tt_closer_drop(void *frame) {
    tt_closer *c = frame;
    if (!c->g) return;
    c->dispose(c->g);
    c->g = NULL;
}

static void tt_closer_spawn(void *g, tt_frame_step step, void (*dispose)(void *)) {
    tt_handle *h = tt_handle_new(sizeof(tt_closer), tt_closer_poll, tt_closer_drop);
    *(tt_closer *)h->frame = (tt_closer){g, step, dispose, 0};
    h->refs = 0;
    tt_task_spawn(&h->task);
}

#ifdef TT_MODULE
static const char tt_loop_source[] =
    "class EventLoop:\n"
    "    def __getattr__(self, name):\n"
    "        raise RuntimeError('the event loop of a compiled module runs the coroutines of that module only')\n"
    "\n"
    "loop = EventLoop()\n";

static PyObject *tt_loop_shown(void) { return tt_py_named_in(tt_loop_source, "loop"); }

static bool tt_loop_tells(PyObject *asyncio, PyObject *loop) {
    PyObject *done = loop ? PyObject_CallMethod(asyncio, "_set_running_loop", "O", loop) : NULL;
    Py_XDECREF(done);
    return done != NULL;
}

static bool tt_loop_free_here(PyObject *asyncio) {
    PyObject *running = asyncio ? PyObject_CallMethod(asyncio, "_get_running_loop", NULL) : NULL;
    bool none = running == Py_None;
    if (running && !none)
        PyErr_SetString(PyExc_RuntimeError, "asyncio.run() cannot be called from a running event loop");
    Py_XDECREF(running);
    return none;
}

static void *tt_loop_claim(void) {
    tt_call kept = tt_leave_begin();
    PyObject *asyncio = PyImport_ImportModule("asyncio");
    PyObject *loop = tt_loop_free_here(asyncio) ? tt_loop_shown() : NULL;
    if (!tt_loop_tells(asyncio, loop)) Py_CLEAR(asyncio);
    Py_XDECREF(loop);
    tt_leave_end(kept);
    if (!asyncio) tt_py_pass();
    return asyncio;
}

static void tt_loop_unclaim(void *asyncio) {
    tt_call kept = tt_leave_begin();
    if (!tt_loop_tells(asyncio, Py_None)) PyErr_WriteUnraisable(asyncio);
    Py_DECREF((PyObject *)asyncio);
    tt_leave_end(kept);
}
#else
static void *tt_loop_claim(void) {
    if (!tt_loop_active) return &tt_loop_active;
    tt_raise(TT_RUNTIME_ERROR, "asyncio.run() cannot be called from a running event loop", 0);
    return NULL;
}

static void tt_loop_unclaim(void *claim) { (void)claim; }
#endif

static void tt_run_end(tt_handle *h) {
    void *claim = tt_loop_claim();
    if (!claim) {
        h->task.state = TT_TASK_CANCELLED;
        tt_task_drop(&h->task);
        return;
    }
    tt_loop_run(&h->task);
    tt_loop_unclaim(claim);
    if (!tt_unwinding && h->task.state == TT_TASK_CANCELLED) {
        if (tt_stop_signal == SIGINT) tt_raise_empty(TT_KEYBOARD_INTERRUPT, 0);
        else tt_task_raise_stopped(&h->task, 0);
    }
}
