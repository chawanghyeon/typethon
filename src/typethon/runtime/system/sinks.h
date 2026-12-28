typedef struct {
    void *at;
} tt_printed;

#ifdef TT_MODULE
static PyObject *tt_py_buffer(void) {
    PyObject *io = PyImport_ImportModule("io");
    PyObject *made = io ? PyObject_CallMethod(io, "StringIO", NULL) : NULL;
    Py_XDECREF(io);
    return made;
}

static bool tt_py_emptied(PyObject *sink) {
    PyObject *start = PyObject_CallMethod(sink, "seek", "i", 0);
    PyObject *cut = start ? PyObject_CallMethod(sink, "truncate", NULL) : NULL;
    Py_XDECREF(start);
    Py_XDECREF(cut);
    return cut != NULL;
}

static bool tt_py_told_sink(PyObject *sink, tt_str *text) {
    PyObject *said = PyUnicode_DecodeUTF8(text->ptr, (Py_ssize_t)text->len, NULL);
    PyObject *done = said ? PyObject_CallMethod(sink, "write", "O", said) : NULL;
    Py_XDECREF(said);
    Py_XDECREF(done);
    return done != NULL;
}
#endif

static void *tt_sink_held(void *sink) {
#ifdef TT_MODULE
    Py_XINCREF((PyObject *)sink);
#else
    if (sink) ((tt_sink *)sink)->held++;
#endif
    return sink;
}

static void tt_sink_let_go(void *sink) {
#ifdef TT_MODULE
    if (!sink) return;
    tt_call kept = tt_leave_begin();
    Py_DECREF((PyObject *)sink);
    tt_leave_end(kept);
#else
    tt_sink *left = sink;
    if (!left || --left->held > 0) return;
    tt_free(left->text.ptr);
    tt_free(left);
#endif
}

static void *tt_sink_now(int line) {
#ifdef TT_MODULE
    PyObject *out = PySys_GetObject("stdout");
    if (!out) tt_raise(TT_ATTRIBUTE_ERROR, "module 'sys' has no attribute 'stdout'", line);
    return out;
#else
    (void)line;
    return tt_out_now;
#endif
}

static void tt_sink_to(void *next) {
#ifdef TT_MODULE
    tt_call kept = tt_leave_begin();
    bool put = PySys_SetObject("stdout", (PyObject *)next) == 0;
    tt_leave_end(kept);
    if (!put) tt_py_pass();
#else
    tt_sink *left = tt_out_now;
    tt_out_now = tt_sink_held(next);
    tt_sink_let_go(left);
#endif
}

#ifndef TT_MODULE
static void tt_sink_last(void) { tt_sink_to(NULL); }
#endif

static void tt_sink_start(tt_printed *into) {
#ifdef TT_MODULE
    tt_call kept = tt_leave_begin();
    into->at = tt_py_buffer();
    tt_leave_end(kept);
    if (!into->at) tt_py_pass();
#else
    tt_on_exit(tt_sink_last);
    into->at = tt_alloc(sizeof(tt_sink));
    *(tt_sink *)into->at = (tt_sink){.held = 1};
#endif
}

static void tt_sink_stderr(tt_printed *into) {
#ifdef TT_MODULE
    into->at = tt_sink_held(PySys_GetObject("stderr"));
#else
    tt_sink_start(into);
    ((tt_sink *)into->at)->error = true;
#endif
}

static tt_str tt_sink_text(tt_printed *from, bool taken, int line) {
    if (!from->at) return tt_no_str();
#ifdef TT_MODULE
    (void)line;
    tt_call kept = tt_leave_begin();
    PyObject *said = PyObject_CallMethod((PyObject *)from->at, "getvalue", NULL);
    Py_ssize_t size = 0;
    const char *text = said ? PyUnicode_AsUTF8AndSize(said, &size) : NULL;
    if (text && taken && size && !tt_py_emptied((PyObject *)from->at)) text = NULL;
    tt_str r = text ? tt_str_new(text, (int64_t)size) : tt_no_str();
    Py_XDECREF(said);
    tt_leave_end(kept);
    if (!text) tt_py_pass();
    return r;
#else
    tt_text *waits = &((tt_sink *)from->at)->text;
    if (!waits->len) return tt_no_str();
    if (!taken) return tt_outside_str(waits->ptr, (int64_t)waits->len, line);
    tt_text text = *waits;
    *waits = (tt_text){0};
    return tt_outside_text(&text, line);
#endif
}

static tt_str tt_sink_seen(tt_printed *from, int line) { return tt_sink_text(from, false, line); }

static tt_str tt_sink_taken(tt_printed *from, int line) { return tt_sink_text(from, true, line); }

static void tt_sink_shut(tt_printed *sink, int line) {
    (void)line;
    if (!sink->at) return;
#ifdef TT_MODULE
    tt_call kept = tt_leave_begin();
    PyObject *done = PyObject_CallMethod((PyObject *)sink->at, "close", NULL);
    if (!done) PyErr_Clear();
    Py_XDECREF(done);
    tt_leave_end(kept);
#else
    tt_sink *shut = sink->at;
    shut->shut = true;
    tt_free(shut->text.ptr);
    shut->text = (tt_text){0};
#endif
}

static void tt_drop_printed(tt_printed *sink) {
    void *held = sink->at;
    sink->at = NULL;
    tt_sink_let_go(held);
}

static tt_printed tt_copy_printed(tt_printed *sink) {
    tt_printed copy = {0};
    tt_str text = tt_sink_seen(sink, 0);
    if (text.len) tt_sink_start(&copy);
#ifdef TT_MODULE
    tt_call kept = tt_leave_begin();
    if (copy.at && !tt_py_told_sink((PyObject *)copy.at, &text)) PyErr_Clear();
    tt_leave_end(kept);
#else
    if (copy.at) tt_text_put(&((tt_sink *)copy.at)->text, text.ptr, (size_t)text.len);
#endif
    tt_drop_str(&text);
    return copy;
}

static tt_printed tt_sink_none(int line) {
    (void)line;
    return (tt_printed){0};
}

static tt_printed tt_sink_was(int line) { return (tt_printed){tt_sink_held(tt_sink_now(line))}; }

static tt_printed tt_sink_enter(tt_printed *into, int line) {
    tt_printed was = tt_sink_was(line);
    if (!tt_unwinding && !into->at) tt_sink_start(into);
    if (!tt_unwinding) tt_sink_to(into->at);
    if (tt_unwinding) tt_drop_printed(&was);
    return was;
}

static void tt_sink_leave(tt_printed *was, int line) {
#ifdef TT_MODULE
    (void)line;
    tt_sink_to(was->at);
#else
    bool lost = tt_out_now && tt_out_now->shut && tt_out_now->text.len;
    tt_sink_to(was->at);
    if (lost) tt_raise(TT_VALUE_ERROR, "I/O operation on closed file", line);
#endif
}
