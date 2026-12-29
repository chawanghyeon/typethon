static bool tt_loop_ready(void) { return true; }

static void tt_task_seen(tt_task *task) { task->seen = true; }

static void tt_task_unseen(tt_task *task) {
    if (task->seen || tt_exits(task->error.error) || TT_USER_QUIT(task->error.error)) return;
    if (task->error.error == TT_KEYBOARD_INTERRUPT) return;
    static const char said[] = "Task exception was never retrieved\n";
    tt_write_error(said, sizeof said - 1);
    tt_trace_print(&task->error);
}

static bool tt_task_cancel(tt_task *t) {
    if (tt_task_finished(t)) return false;
    t->cancels++;
    tt_task_interrupt(t);
    return true;
}

static int32_t tt_task_cancels(tt_task *task) { return task->cancels; }

static int32_t tt_task_uncancel(tt_task *task) { return task->cancels > 0 ? --task->cancels : 0; }

static void tt_cancel_raise(tt_task *t, int line) {
    (void)t;
    tt_raise_cancelled(line);
}

static bool tt_loop_here(void) { return tt_loop_active && !tt_closing; }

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
