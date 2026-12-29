static void tt_py_passed(tt_site at) {
    tt_py_held held = tt_py_hold();
    PyCodeObject *code = PyCode_NewEmpty(at.file, at.function, at.line);
    PyObject *names = code ? PyDict_New() : NULL;
    PyFrameObject *frame = names ? PyFrame_New(PyThreadState_Get(), code, names, NULL) : NULL;
    PyErr_Clear();
    tt_py_unhold(held);
    if (frame) PyTraceBack_Here(frame);
    Py_XDECREF((PyObject *)frame);
    Py_XDECREF(names);
    Py_XDECREF((PyObject *)code);
}

static void tt_py_traced(PyObject *o, tt_trace *t) {
    if (!t->len) return;
    tt_py_held held = tt_py_hold();
    tt_py_again(o);
    for (int64_t i = 0; i < t->len; i++)
        if (tt_trace_at(t, i) >= 0) tt_py_passed(tt_site_at(tt_trace_at(t, i)));
    t->len = 0;
    Py_XDECREF(tt_py_fetched());
    tt_py_unhold(held);
}
