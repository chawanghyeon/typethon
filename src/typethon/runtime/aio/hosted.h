#include <structmember.h>

typedef struct {
    tt_py_object head;
    tt_handle *h;
    PyObject *(*result)(tt_handle *h);
    const char *name, *path;
    int64_t home;
} tt_py_coroutine;

static tt_py_coroutine *tt_host_own(PyObject *self) { return (tt_py_coroutine *)self; }

static bool tt_host_take(void);
static void tt_host_give(void);

static const char tt_host_source[] =
    "import asyncio\n"
    "from asyncio import events\n"
    "def tools(interrupt):\n"
    "    class Waiting(asyncio.Future):\n"
    "        def __init__(self, loop, task):\n"
    "            super().__init__(loop=loop)\n"
    "            self.task = task\n"
    "            self._asyncio_future_blocking = True\n"
    "        def cancel(self, msg=None):\n"
    "            return not self.done() and interrupt(self.task, msg)\n"
    "    def seen(task):\n"
    "        return task.done() and not task.cancelled() and task.exception()\n"
    "    def later(loop, wait, ring):\n"
    "        return loop.call_later(wait, ring)\n"
    "    def left(loop, poller):\n"
    "        return loop.is_closed() or loop.remove_reader(poller)\n"
    "    return events._get_running_loop, asyncio.current_task, asyncio.run, Waiting, seen, later, left\n";

enum { TT_HOST_RUNNING, TT_HOST_CURRENT, TT_HOST_RUN, TT_HOST_WAITING, TT_HOST_SEEN, TT_HOST_LATER, TT_HOST_LEFT };

static TT_THREAD PyObject *tt_host_loop;
static TT_THREAD PyObject *tt_host_alarm;
static TT_THREAD PyObject *tt_host_words;
static TT_THREAD int64_t tt_host_due;

static int64_t tt_host_home(void) {
    static int64_t last;
    static TT_THREAD int64_t mine;
    if (!mine) mine = ++last;
    return mine;
}

static void tt_host_stop(tt_task *task) {
    tt_task_interrupt(task);
    PyObject *kind = tt_host_words && task->cancelling ? tt_py_error_type(TT_CANCELLED_ERROR, true) : NULL;
    if (kind) Py_XSETREF(task->thrown, PyObject_CallOneArg(kind, tt_host_words));
    PyErr_Clear();
}

static PyObject *tt_host_interrupt(PyObject *none, PyObject *const *given, Py_ssize_t n) {
    (void)none;
    (void)n;
    tt_task *task = PyLong_AsVoidPtr(given[0]);
    if (!task || tt_task_finished(task)) Py_RETURN_FALSE;
    PyObject *outer = tt_host_words;
    tt_host_words = given[1] == Py_None ? NULL : given[1];
    tt_host_stop(task);
    tt_host_words = outer;
    Py_RETURN_TRUE;
}

static PyObject *tt_host_tool(int k) {
    static PyObject *tools;
    static PyMethodDef interrupt = {"interrupt", (PyCFunction)(void (*)(void))tt_host_interrupt, METH_FASTCALL, NULL};
    if (!tools) {
        PyObject *make = tt_py_named_in(tt_host_source, "tools");
        PyObject *given = make ? PyCFunction_New(&interrupt, NULL) : NULL;
        if (given) tools = PyObject_CallOneArg(make, given);
        Py_XDECREF(given);
        Py_XDECREF(make);
    }
    return tools ? PyTuple_GET_ITEM(tools, k) : NULL;
}

static PyObject *tt_host_running(void) {
    PyObject *running = tt_host_tool(TT_HOST_RUNNING), *loop = running ? PyObject_CallNoArgs(running) : NULL;
    if (loop != Py_None) return loop;
    Py_DECREF(loop);
    PyErr_SetString(PyExc_RuntimeError, "no running event loop");
    return NULL;
}

static bool tt_host_left(void) {
    PyObject *left = tt_host_tool(TT_HOST_LEFT);
    PyObject *r = left ? PyObject_CallFunction(left, "Oi", tt_host_loop, tt_poller) : NULL;
    Py_XDECREF(r);
    PyErr_Clear();
    return r == Py_True;
}

static void tt_host_unwait(tt_task *task) {
    PyObject *waits = task->waits, *none = waits ? PyLong_FromLong(0) : NULL;
    task->waits = NULL;
    if (none && PyObject_SetAttrString(waits, "task", none) < 0) PyErr_Clear();
    Py_XDECREF(none);
    Py_XDECREF(waits);
}

static void tt_host_forget(tt_task *task) {
    if (!task->py && !task->waits && !task->thrown && !task->outside) return;
    tt_py_aside kept = tt_py_put_aside();
    PyObject *held[] = {task->py, task->thrown, task->outside};
    task->py = task->thrown = task->outside = NULL;
    tt_host_unwait(task);
    for (int i = 0; i < 3; i++) Py_XDECREF(held[i]);
    tt_py_take_back(kept);
}

static void tt_host_alarm_off(void) {
    if (tt_host_alarm) Py_XDECREF(PyObject_CallMethod(tt_host_alarm, "cancel", NULL));
    PyErr_Clear();
}

static void tt_host_leave(void) {
    if (!tt_host_loop) return;
    while (tt_live_head) {
        tt_task *task = tt_live_head;
        tt_live_remove(task);
        tt_host_forget(task);
    }
    tt_host_alarm_off();
    Py_CLEAR(tt_host_alarm);
    tt_ready_head = tt_ready_tail = NULL;
    tt_ready_len = 0;
    tt_loop_shut();
    tt_loop_close_fds();
    tt_loop_active = false;
    Py_CLEAR(tt_host_loop);
}

static bool tt_host_idle(void) {
    return tt_ready_len == 0 && tt_timer_len == 0 && tt_watching == 0 && tt_jobs_out == 0;
}

static bool tt_host_enter(bool alone) {
    PyObject *loop = tt_host_running();
    if (!loop && alone) {
        PyErr_Clear();
        return true;
    }
    bool same = loop && loop == tt_host_loop;
    if (loop && !same && tt_host_loop && !tt_host_left() && !tt_host_idle()) {
        PyErr_SetString(PyExc_RuntimeError, "the module still works on another event loop of this thread");
        Py_CLEAR(loop);
    }
    if (loop && !same) {
        tt_host_leave();
        tt_host_loop = Py_NewRef(loop);
    }
    Py_XDECREF(loop);
    return loop != NULL;
}

static PyObject *tt_host_turn(PyObject *none, PyObject *number) {
    (void)none;
    if (tt_ready_head && tt_ready_head->turn == PyLong_AsLongLong(number)) tt_task_step(tt_ready_pop());
    Py_RETURN_NONE;
}

static void tt_host_soon(void) {
    static PyMethodDef turn = {"turn", tt_host_turn, METH_O, NULL};
    static PyObject *made;
    if (!tt_host_loop) return;
    tt_py_aside kept = tt_py_put_aside();
    if (!made) made = PyCFunction_New(&turn, NULL);
    if (made) Py_XDECREF(PyObject_CallMethod(tt_host_loop, "call_soon", "OL", made, (long long)tt_host_turns));
    PyErr_Clear();
    tt_py_take_back(kept);
}

static PyObject *tt_host_ring(PyObject *none, PyObject *unused) {
    (void)none;
    (void)unused;
    Py_CLEAR(tt_host_alarm);
    int64_t end = tt_loop_now() + 1;
    tt_timers_run(end);
    if (tt_timer_len > 0) tt_host_timed();
    Py_RETURN_NONE;
}

static void tt_host_timed(void) {
    static PyMethodDef ring = {"ring", tt_host_ring, METH_NOARGS, NULL};
    static PyObject *made;
    int64_t due = tt_timers[0].due;
    if (!tt_host_loop || (tt_host_alarm && tt_host_due <= due)) return;
    tt_py_aside kept = tt_py_put_aside();
    tt_host_alarm_off();
    if (!made) made = PyCFunction_New(&ring, NULL);
    int64_t left = due - tt_loop_now();
    PyObject *later = made ? tt_host_tool(TT_HOST_LATER) : NULL;
    double wait = left > 0 ? (double)left / 1e9 : 0.0;
    PyObject *alarm = later ? PyObject_CallFunction(later, "OdO", tt_host_loop, wait, made) : NULL;
    PyErr_Clear();
    Py_XSETREF(tt_host_alarm, alarm);
    tt_host_due = due;
    tt_py_take_back(kept);
}

static PyObject *tt_host_heard(PyObject *none, PyObject *unused) {
    (void)none;
    (void)unused;
    int64_t n = tt_poll_wait(0);
    if (n < 0) n = 0;
    tt_loop_turned(n);
    if (tt_jobs_out) tt_jobs_reap();
    for (int64_t i = 0; i < n; i++) tt_poll_dispatch(i);
    if (tt_unwinding) return tt_py_raise();
    Py_RETURN_NONE;
}

static bool tt_host_listen(void) {
    static PyMethodDef heard = {"heard", tt_host_heard, METH_NOARGS, NULL};
    static PyObject *made;
    tt_call kept = tt_call_aside();
    if (!made) made = PyCFunction_New(&heard, NULL);
    PyObject *r = made ? PyObject_CallMethod(tt_host_loop, "add_reader", "iO", tt_poller, made) : NULL;
    Py_XDECREF(r);
    tt_call_back(kept);
    if (!r) tt_py_pass();
    return r != NULL;
}

static bool tt_loop_ready(void) {
    if (tt_loop_active) return true;
    if (!tt_host_loop) {
        tt_raise(TT_RUNTIME_ERROR, "no running event loop", 0);
        return false;
    }
    bool opened = tt_poller_open() && tt_loop_pipe() && tt_poller_add_wake();
    if (!opened) tt_loop_oserror(errno);
    tt_loop_active = opened && tt_host_listen();
    if (!tt_loop_active) tt_loop_close_fds();
    return tt_loop_active;
}

static bool tt_loop_here(void) {
    tt_py_aside kept = tt_py_put_aside();
    PyObject *loop = tt_host_running();
    Py_XDECREF(loop);
    tt_py_take_back(kept);
    return loop != NULL;
}

static PyObject *tt_host_task(tt_task *task) {
    PyObject *current = task->py || !task->running ? NULL : tt_host_tool(TT_HOST_CURRENT);
    if (current) task->py = PyObject_CallNoArgs(current);
    PyErr_Clear();
    return task->py == Py_None ? NULL : task->py;
}

static int32_t tt_host_asked(tt_task *task, const char *name, PyObject *words) {
    tt_py_aside kept = tt_py_put_aside();
    PyObject *py = tt_host_task(task), *r = py ? PyObject_CallMethod(py, name, words ? "O" : NULL, words) : NULL;
    long found = r ? PyLong_AsLong(r) : 0;
    Py_XDECREF(r);
    PyErr_Clear();
    tt_py_take_back(kept);
    return (int32_t)found;
}

static bool tt_host_wake(tt_task *task) {
    if (!task->cooperative) return false;
    if (task->away) {
        tt_host_asked(task, "cancel", NULL);
        tt_host_asked(task, "uncancel", NULL);
    }
    if (!task->waits || task->running) return true;
    tt_py_aside kept = tt_py_put_aside();
    Py_XDECREF(PyObject_CallMethod(task->waits, "set_result", "O", Py_None));
    PyErr_Clear();
    tt_py_take_back(kept);
    return true;
}

static int32_t tt_task_cancels(tt_task *task) { return tt_host_asked(task, "cancelling", NULL); }

static int32_t tt_task_uncancel(tt_task *task) { return tt_host_asked(task, "uncancel", NULL); }

static bool tt_task_cancel(tt_task *task) {
    bool ends = tt_task_finished(task);
    if (!ends && task->cooperative && (task->py || task->running))
        return tt_host_asked(task, "cancel", tt_host_words) != 0;
    if (ends) return false;
    tt_py_aside kept = tt_py_put_aside();
    tt_host_stop(task);
    tt_py_take_back(kept);
    return true;
}

static void tt_task_unseen(tt_task *task) { (void)task; }

static void tt_task_seen(tt_task *task) {
    if (!task->py) return;
    tt_py_aside kept = tt_py_put_aside();
    PyObject *seen = tt_host_tool(TT_HOST_SEEN);
    if (seen) Py_XDECREF(PyObject_CallOneArg(seen, task->py));
    PyErr_Clear();
    tt_py_take_back(kept);
}

static void tt_cancel_raise(tt_task *task, int line) {
    PyObject *given = task ? task->thrown : NULL;
    if (!given) {
        tt_raise_cancelled(line);
        return;
    }
    task->thrown = NULL;
    tt_py_pass_value(given);
}

static PyObject *tt_host_waiting(tt_task *task) {
    PyObject *loop = tt_host_running(), *kind = loop ? tt_host_tool(TT_HOST_WAITING) : NULL;
    PyObject *at = kind ? PyLong_FromVoidPtr(task) : NULL;
    if (at) task->waits = PyObject_CallFunctionObjArgs(kind, loop, at, NULL);
    Py_XDECREF(at);
    Py_XDECREF(loop);
    return Py_XNewRef(task->waits);
}

static PyObject *tt_host_yielded(tt_task *task) {
    PyObject *outside = task->outside;
    task->outside = NULL;
    if (outside) return outside;
    return task->state == TT_TASK_READY ? Py_NewRef(Py_None) : tt_host_waiting(task);
}

static PyObject *tt_host_result(tt_py_coroutine *c, tt_handle *h) {
    tt_task *task = &h->task;
    if (task->failed || task->stopped) tt_reraise(&task->error);
    else if (task->state == TT_TASK_CANCELLED) tt_cancel_raise(task, 0);
    if (tt_unwinding) return tt_py_raise();
    return c->result ? c->result(h) : Py_NewRef(Py_None);
}

static PySendResult tt_host_step(tt_py_coroutine *c, PyObject **out) {
    tt_handle *h = c->h;
    tt_task *task = &h->task;
    *out = NULL;
    c->home = tt_host_home();
    if (!tt_host_take()) return PYGEN_ERROR;
    tt_host_unwait(task);
    do {
        if (PyErr_Occurred()) {
            Py_XSETREF(task->thrown, tt_py_fetched());
            task->cancelling = true;
        }
        tt_task_step(task);
        if (!tt_task_finished(task)) *out = tt_host_yielded(task);
    } while (!*out && !tt_task_finished(task));
    bool done = !*out;
    if (done) {
        c->h = NULL;
        *out = tt_host_result(c, h);
        tt_drop_Task(&h);
    }
    tt_host_give();
    return *out ? done ? PYGEN_RETURN : PYGEN_NEXT : PYGEN_ERROR;
}

static bool tt_host_away(tt_py_coroutine *c) { return c->home && c->home != tt_host_home(); }

static bool tt_host_goes(tt_py_coroutine *c) {
    if (!c->h) PyErr_SetString(PyExc_RuntimeError, "cannot reuse already awaited coroutine");
    else if (c->h->task.running) PyErr_SetString(PyExc_ValueError, "coroutine already executing");
    else if (tt_host_away(c)) PyErr_SetString(PyExc_RuntimeError, "the coroutine began on another thread");
    else return true;
    return false;
}

static PyObject *tt_host_awaited(PyObject *self) {
    tt_handle *h = tt_host_own(self)->h;
    if (!h || !h->task.started) return Py_NewRef(self);
    PyErr_SetString(PyExc_RuntimeError, "coroutine is being awaited already");
    return NULL;
}

static PySendResult tt_host_send(PyObject *self, PyObject *given, PyObject **out) {
    tt_py_coroutine *c = tt_host_own(self);
    *out = NULL;
    if (!tt_host_goes(c) || !tt_host_enter(true)) return PYGEN_ERROR;
    if (given && given != Py_None && !c->h->task.started) {
        PyErr_SetString(PyExc_TypeError, "can't send non-None value to a just-started coroutine");
        return PYGEN_ERROR;
    }
    return tt_host_step(c, out);
}

static PyObject *tt_host_handed(PySendResult how, PyObject *out) {
    return how == PYGEN_RETURN ? tt_py_ended(tt_py_returned(out)) : out;
}

static PyObject *tt_host_sent(PyObject *self, PyObject *given) {
    PyObject *out;
    PySendResult how = tt_host_send(self, given, &out);
    return tt_host_handed(how, out);
}

static PyObject *tt_host_next(PyObject *self) { return tt_host_sent(self, Py_None); }

static bool tt_host_end(tt_py_coroutine *c) {
    if (!tt_host_take()) return false;
    tt_handle *h = c->h;
    c->h = NULL;
    tt_host_unwait(&h->task);
    if (!tt_task_finished(&h->task)) tt_task_cancel_now(&h->task);
    tt_drop_Task(&h);
    tt_host_give();
    return true;
}

static PySendResult tt_host_thrown(tt_py_coroutine *c, PyObject *value, PyObject **out) {
    tt_task *task = &c->h->task;
    tt_task_interrupt_wait(task);
    Py_XSETREF(task->thrown, value);
    task->cancelling = !task->away;
    if (!tt_host_enter(true)) PyErr_Clear();
    return tt_host_step(c, out);
}

static void tt_host_unstarted(PyObject *value) {
    if (!PyErr_GivenExceptionMatches(value, PyExc_StopIteration)) {
        tt_py_again(value);
        return;
    }
    PyObject *told = PyObject_CallFunction(PyExc_RuntimeError, "s", "coroutine raised StopIteration");
    if (!told) return;
    PyException_SetCause(told, Py_NewRef(value));
    PyException_SetContext(told, Py_NewRef(value));
    PyErr_SetObject(PyExc_RuntimeError, told);
    Py_DECREF(told);
}

static PyObject *tt_host_throw(PyObject *self, PyObject *const *given, Py_ssize_t n) {
    tt_py_coroutine *c = tt_host_own(self);
    PyObject *value = tt_py_error_given(given, n), *out = NULL;
    if (!value) return NULL;
    if (tt_host_goes(c) && c->h->task.started) {
        PySendResult how = tt_host_thrown(c, value, &out);
        return tt_host_handed(how, out);
    }
    if (!PyErr_Occurred() && tt_host_end(c)) tt_host_unstarted(value);
    Py_DECREF(value);
    return NULL;
}

static PyObject *tt_host_closed(PyObject *self, PyObject *unused) {
    (void)unused;
    tt_py_coroutine *c = tt_host_own(self);
    if (!c->h) Py_RETURN_NONE;
    if (!tt_host_goes(c)) return NULL;
    if (!c->h->task.started) return tt_host_end(c) ? Py_NewRef(Py_None) : NULL;
    PyObject *leaves = PyObject_CallNoArgs(PyExc_GeneratorExit), *out = NULL;
    PySendResult how = leaves ? tt_host_thrown(c, leaves, &out) : PYGEN_ERROR;
    if (how == PYGEN_NEXT) PyErr_SetString(PyExc_RuntimeError, "coroutine ignored GeneratorExit");
    if (how == PYGEN_RETURN && TT_PYTHON >= 313) return out;
    Py_XDECREF(out);
    if (how == PYGEN_ERROR && !PyErr_ExceptionMatches(PyExc_GeneratorExit)) return NULL;
    if (how == PYGEN_ERROR) PyErr_Clear();
    return how == PYGEN_NEXT ? NULL : Py_NewRef(Py_None);
}

static void tt_host_dealloc(PyObject *self) {
    tt_py_unseen(self);
    tt_py_aside kept = tt_py_put_aside();
    tt_py_coroutine *c = tt_host_own(self);
    if (c->h && c->path && !c->h->task.started &&
        PyErr_WarnFormat(PyExc_RuntimeWarning, 1, "coroutine '%s' was never awaited", c->path) < 0)
        PyErr_WriteUnraisable((PyObject *)Py_TYPE(self));
    bool away = c->h && tt_host_away(c);
    PyObject *closed = c->h && !away ? tt_host_closed(self, NULL) : Py_NewRef(Py_None);
    if (!closed) PyErr_WriteUnraisable((PyObject *)Py_TYPE(self));
    Py_XDECREF(closed);
    if (away) tt_host_unwait(&c->h->task);
    else if (c->h && !tt_host_end(c)) PyErr_Clear();
    tt_py_take_back(kept);
    tt_py_free(self);
}

static PyMethodDef tt_host_methods[] = {{"send", tt_host_sent, METH_O, NULL},
                                        {"throw", (PyCFunction)(void (*)(void))tt_host_throw, METH_FASTCALL, NULL},
                                        {"close", tt_host_closed, METH_NOARGS, NULL},
                                        {NULL, NULL, 0, NULL}};
static PyMemberDef tt_host_members[] = {
    {"__name__", T_STRING, offsetof(tt_py_coroutine, name), READONLY, NULL},
    {"__qualname__", T_STRING, offsetof(tt_py_coroutine, path), READONLY, NULL},
    {NULL, 0, 0, 0, NULL}};
static PyType_Slot tt_host_slots[] = {{Py_am_await, (void *)tt_host_awaited},
                                      {Py_am_send, (void *)tt_host_send},
                                      {Py_tp_iternext, (void *)tt_host_next},
                                      {Py_tp_methods, (void *)tt_host_methods},
                                      {Py_tp_members, (void *)tt_host_members},
                                      {Py_tp_dealloc, (void *)tt_host_dealloc},
                                      {0, NULL}};
static PyType_Spec tt_host_spec = {"builtins.coroutine", sizeof(tt_py_coroutine), 0,
                                   Py_TPFLAGS_DEFAULT | Py_TPFLAGS_DISALLOW_INSTANTIATION, tt_host_slots};

static PyObject *tt_host_driver(tt_handle *h, PyObject *(*result)(tt_handle *h)) {
    static PyTypeObject *type;
    if (!type) type = (PyTypeObject *)PyType_FromSpec(&tt_host_spec);
    tt_py_coroutine *c = type ? (tt_py_coroutine *)tt_py_alloc(type, sizeof *c) : NULL;
    if (!c) return NULL;
    h->refs++;
    c->h = h;
    c->result = result;
    c->name = c->path = NULL;
    c->home = 0;
    return (PyObject *)c;
}

static PyObject *tt_host_made(tt_handle *h, PyObject *(*result)(tt_handle *h), const char *name, const char *path) {
    PyObject *made = tt_host_driver(h, result);
    if (made) {
        ((tt_py_coroutine *)made)->name = name;
        ((tt_py_coroutine *)made)->path = path;
    } else {
        tt_task_cancel_now(&h->task);
    }
    tt_drop_Task(&h);
    return made;
}

static void tt_host_spawn(tt_task *task) {
    tt_call kept = tt_call_aside();
    PyObject *driver = tt_host_enter(false) ? tt_host_driver((tt_handle *)task, NULL) : NULL;
    if (driver) tt_host_own(driver)->home = tt_host_home();
    PyObject *py = driver ? PyObject_CallMethod(tt_host_loop, "create_task", "O", driver) : NULL;
    if (py) task->py = py;
    tt_py_held held = tt_py_hold();
    if (!py) tt_task_cancel_now(task);
    Py_XDECREF(driver);
    tt_py_unhold(held);
    tt_call_back(kept);
    if (!py) tt_py_pass();
}

static void tt_run_end(tt_handle *h) {
    tt_call kept = tt_leave_begin();
    tt_py_bits alone = tt_py_hand_out(&kept);
    PyObject *driver = tt_host_driver(h, NULL), *run = driver ? tt_host_tool(TT_HOST_RUN) : NULL;
    PyObject *r = run ? PyObject_CallOneArg(run, driver) : NULL;
    tt_py_held held = tt_py_hold();
    if (driver && !r) Py_XDECREF(tt_host_closed(driver, NULL));
    PyErr_Clear();
    Py_XDECREF(driver);
    Py_XDECREF(r);
    if (tt_host_loop && tt_host_left()) tt_host_leave();
    tt_py_hand_back(&kept, alone);
    tt_leave_end(kept);
    tt_py_unhold(held);
    if (r) return;
    if (!h->task.failed) {
        tt_py_pass();
        return;
    }
    PyErr_Clear();
    tt_reraise(&h->task.error);
}
