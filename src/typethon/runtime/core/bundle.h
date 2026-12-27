typedef struct {
    const char *name;
    bool (*run)(void);
    struct PyModuleDef *made_from;
    const int *reached;
    int count;
    PyObject *module;
    enum { TT_FILE_NEW, TT_FILE_RUNNING, TT_FILE_DONE } state;
    bool announced;
} tt_py_file;

static unsigned long tt_py_loader;

static bool tt_py_run_file(tt_py_file *f) {
    if (f->state != TT_FILE_NEW) return true;
    f->state = TT_FILE_RUNNING;
    bool ok = f->run();
    f->state = ok ? TT_FILE_DONE : TT_FILE_NEW;
    return ok;
}

static bool tt_py_run_part(void (*part)(void), const tt_py_use *uses, int n) {
    if (!tt_py_take(uses, n)) {
        tt_py_pass();
        return false;
    }
    part();
    tt_py_give(uses, n);
    return !tt_unwinding;
}

static bool tt_py_half_loaded(const tt_py_file *files, const tt_py_file *f) {
    for (int k = 0; k < f->count; k++) {
        const tt_py_file *other = &files[f->reached[k]];
        if (other->state != TT_FILE_RUNNING) continue;
        PyErr_Format(PyExc_ImportError, "cannot import '%s' while '%s', which it uses, is still loading", f->name,
                     other->name);
        return true;
    }
    return false;
}

static bool tt_py_load_file(tt_py_file *files, tt_py_file *f) {
    unsigned long me = PyThread_get_thread_ident(), before = tt_py_loader;
    while (tt_py_loader && tt_py_loader != me) {
        if (PyErr_CheckSignals() != 0) return false;
        struct timespec moment = {0, 1000000};
        Py_BEGIN_ALLOW_THREADS nanosleep(&moment, NULL);
        Py_END_ALLOW_THREADS before = tt_py_loader;
    }
    if (tt_py_half_loaded(files, f)) return false;
    tt_py_loader = me;
    bool ok = true;
    for (int k = 0; ok && k < f->count; k++) ok = tt_py_run_file(&files[f->reached[k]]);
    tt_py_loader = before;
    if (!ok) tt_py_raise();
    return ok;
}

static bool tt_py_announce(tt_py_file *files, tt_py_file *f) {
    if (f->announced) return true;
    f->announced = true;
    for (int k = 0; k < f->count; k++) {
        tt_py_file *other = &files[f->reached[k]];
        if (!other->module || other->announced) continue;
        PyObject *made = PyImport_ImportModule(other->name);
        if (!made) return f->announced = false;
        Py_DECREF(made);
    }
    return true;
}

static PyObject *tt_py_module_of(tt_py_file *files, size_t n, PyObject *name) {
    for (size_t k = 0; k < n; k++) {
        tt_py_file *f = &files[k];
        if (!f->module || PyUnicode_CompareWithASCIIString(name, f->name) != 0) continue;
        if (!tt_py_only_interpreter(f->name) || !tt_py_load_file(files, f) || !tt_py_announce(files, f)) return NULL;
        return Py_NewRef(f->module);
    }
    PyErr_Format(PyExc_ImportError, "no module %R", name);
    return NULL;
}

static bool tt_py_modules_made(tt_py_file *files, size_t n) {
    for (size_t k = 0; k < n; k++)
        if (files[k].made_from && !(files[k].module = PyModule_Create(files[k].made_from))) return false;
    return true;
}

static bool tt_py_show(PyObject *m, const char *name, PyObject *o) {
    return PyModule_AddObjectRef(m, name, o) == 0;
}

static bool tt_py_show_from(PyObject *m, const char *name, PyObject *home, const char *there) {
    PyObject *o = PyObject_GetAttrString(home, there);
    bool ok = o && tt_py_show(m, name, o);
    Py_XDECREF(o);
    return ok;
}
