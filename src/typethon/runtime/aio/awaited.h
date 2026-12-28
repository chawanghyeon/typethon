typedef struct {
    PyObject *steps, *made;
} tt_Apackage;

static PyObject *tt_py_fetched(void);
static void tt_py_again(PyObject *value);
static PyObject *tt_py_error_type(tt_error code, bool load);

static bool tt_package_marked(PyObject *o) {
    PyObject *code = PyGen_CheckExact(o) ? PyObject_GetAttrString(o, "gi_code") : NULL;
    bool marked = code && ((PyCodeObject *)code)->co_flags & CO_ITERABLE_COROUTINE;
    Py_XDECREF(code);
    PyErr_Clear();
    return marked;
}

static PyObject *tt_package_steps(PyObject *o) {
    if (PyCoro_CheckExact(o) || tt_package_marked(o)) return Py_NewRef(o);
    PyAsyncMethods *methods = Py_TYPE(o)->tp_as_async;
    PyObject *steps = methods && methods->am_await ? methods->am_await(o) : NULL;
    const char *name = Py_TYPE(steps ? steps : o)->tp_name;
    if (steps && PyCoro_CheckExact(steps)) PyErr_SetString(PyExc_TypeError, "__await__() returned a coroutine");
    else if (steps && !PyIter_Check(steps))
        PyErr_Format(PyExc_TypeError, "__await__() returned non-iterator of type '%.100s'", name);
    else if (!steps && !PyErr_Occurred())
        PyErr_Format(PyExc_TypeError, TT_PYTHON < 314 ? "object %.100s can't be used in 'await' expression"
                                                      : "'%.100s' object can't be awaited", name);
    if (PyErr_Occurred()) Py_CLEAR(steps);
    return steps;
}

static tt_Apackage tt_package_started(tt_package *v) {
    tt_visit visit = tt_visit_begin();
    tt_Apackage a = {tt_package_steps(v->o), NULL};
    tt_visit_end(visit);
    return a;
}

static PyObject *tt_package_cancelled(tt_task *task) {
    PyObject *thrown = task->thrown;
    task->thrown = NULL;
    if (!tt_cancel_taken(task) || thrown) return thrown;
    return PyObject_CallNoArgs(tt_py_error_type(TT_CANCELLED_ERROR, true));
}

static PySendResult tt_package_stopped(PyObject **out) {
    if (!PyErr_ExceptionMatches(PyExc_StopIteration)) return PYGEN_ERROR;
    PyObject *stop = tt_py_fetched();
    *out = PyObject_GetAttrString(stop, "value");
    Py_DECREF(stop);
    return *out ? PYGEN_RETURN : PYGEN_ERROR;
}

static PySendResult tt_package_step(PyObject *steps, PyObject *thrown, PyObject **out) {
    if (!thrown) return PyIter_Send(steps, Py_None, out);
    PyObject *method = PyObject_GetAttrString(steps, "throw");
    if (!method) {
        PyErr_Clear();
        tt_py_again(thrown);
        return PYGEN_ERROR;
    }
    *out = PyObject_CallOneArg(method, thrown);
    Py_DECREF(method);
    return *out ? PYGEN_NEXT : tt_package_stopped(out);
}

static tt_visit tt_package_visit(void) {
    memset(&tt_py_lends, 0xff, sizeof tt_py_lends);
    return tt_visit_begin();
}

static bool tt_poll_Apackage(tt_Apackage *a, tt_task *task) {
    task->away = false;
    PyObject *out = NULL;
    tt_visit visit = tt_package_visit();
    PyObject *thrown = tt_package_cancelled(task);
    PySendResult how = tt_package_step(a->steps, thrown, &out);
    Py_XDECREF(thrown);
    if (how != PYGEN_NEXT) {
        tt_py_let_go(a->steps);
        a->steps = NULL;
        a->made = out;
    }
    tt_visit_end(visit);
    if (how != PYGEN_NEXT) return true;
    task->outside = out;
    task->away = true;
    return false;
}

static tt_package tt_taken_Apackage(tt_Apackage *a) {
    tt_package made = {a->made};
    a->made = NULL;
    return made;
}

static void tt_drop_Apackage(tt_Apackage *a) {
    PyObject *steps = a->steps;
    a->steps = NULL;
    if (a->made) tt_py_let_go(a->made);
    a->made = NULL;
    if (!steps) return;
    tt_visit visit = tt_package_visit();
    PyObject *close = PyObject_GetAttrString(steps, "close");
    if (!close) PyErr_Clear();
    PyObject *closed = close ? PyObject_CallNoArgs(close) : NULL;
    Py_XDECREF(closed);
    Py_XDECREF(close);
    tt_py_let_go(steps);
    tt_visit_end(visit);
}
