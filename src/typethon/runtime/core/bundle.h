typedef struct {
    const char *name;
    bool (*run)(void);
    struct PyModuleDef *made_from;
    const int *reached;
    uint16_t count, shown;
    PyObject *module;
    enum { TT_FILE_NEW, TT_FILE_RUNNING, TT_FILE_DONE } state;
    bool announced, package;
    unsigned long by;
    const char *asked;
} tt_py_file;

static bool tt_py_a_file_failed;

static tt_py_file *tt_py_reached(tt_py_file *files, const tt_py_file *f, int k) { return &files[f->reached[k]]; }

static bool tt_py_run_file(tt_py_file *files, tt_py_file *f) {
    if (f->state == TT_FILE_RUNNING) return true;
    if (f->state == TT_FILE_DONE) {
        for (int k = 0; tt_py_a_file_failed && k < f->count; k++) {
            tt_py_file *again = tt_py_reached(files, f, k);
            if (again->state == TT_FILE_NEW && !tt_py_run_file(files, again)) return false;
        }
        return true;
    }
    f->state = TT_FILE_RUNNING;
    PyObject *outer = tt_py_loading;
    tt_py_loading = f->module;
    bool ok = f->run();
    tt_py_loading = outer;
    f->state = ok ? TT_FILE_DONE : TT_FILE_NEW;
    tt_py_a_file_failed |= !ok;
    return ok;
}

static bool tt_py_run_package(const char *name) {
    PyObject *package = PyImport_ImportModule(name);
    if (!package) tt_py_pass();
    Py_XDECREF(package);
    return package != NULL;
}

static bool tt_py_handed_on(const tt_py_file *home, const char *name, const tt_py_file *to, const char *local) {
    PyObject *o = PyObject_GetAttrString(home->module, name);
    if (!o) PyErr_Clear();
    bool ok = !o || PyModule_AddObjectRef(to->module, local, o) == 0;
    Py_XDECREF(o);
    if (!ok) tt_py_pass();
    return ok;
}

static bool tt_py_run_part(void (*part)(void), const tt_py_use *uses, int n) {
    if (!tt_py_take(uses, n)) {
        tt_py_pass();
        return false;
    }
    tt_py_taken = (tt_py_bits){0};
    part();
    tt_py_give(uses, n);
    return !tt_unwinding;
}

static bool tt_py_half_loaded(const tt_py_file *f, const tt_py_file *other) {
    PyErr_Format(PyExc_ImportError, "cannot import '%s' while '%s', which it uses, is still loading", f->name,
                 other->name);
    return false;
}

static bool tt_py_away(const tt_py_file *f, unsigned long me) { return f->state != TT_FILE_DONE && f->by && f->by != me; }

static bool tt_py_free_to_load(tt_py_file *files, const tt_py_file *f, unsigned long me) {
    for (int k = 0; k < f->count; k++) {
        const tt_py_file *other = tt_py_reached(files, f, k);
        if (other->state == TT_FILE_RUNNING && other->by == me && !other->package) return tt_py_half_loaded(f, other);
        if (!tt_py_away(other, me)) continue;
        PyObject *awaited = PyImport_ImportModule(other->asked);
        if (!awaited) PyErr_Clear();
        Py_XDECREF(awaited);
        if (PyErr_CheckSignals() != 0) return false;
        if (tt_py_away(other, me)) return tt_py_half_loaded(f, other);
        k = -1;
    }
    return true;
}

static bool tt_py_load_file(tt_py_file *files, tt_py_file *f) {
    unsigned long me = PyThread_get_thread_ident();
    if (!tt_py_free_to_load(files, f, me)) return false;
    bool *claimed = calloc((size_t)f->count, sizeof *claimed), ok = true;
    if (!claimed) tt_out_of_memory();
    for (int k = 0; k < f->count; k++) {
        tt_py_file *needed = tt_py_reached(files, f, k);
        if ((claimed[k] = !needed->by)) needed->by = me, needed->asked = f->name;
    }
    for (int k = 0; ok && k < f->count; k++) ok = tt_py_run_file(files, tt_py_reached(files, f, k));
    for (int k = 0; k < f->count; k++)
        if (claimed[k]) tt_py_reached(files, f, k)->by = 0;
    free(claimed);
    if (!ok) tt_py_raise();
    return ok;
}

static bool tt_py_shown_by_another_thread(void) {
    PyObject *raised = PyErr_Occurred();
    if (!raised || strcmp(((PyTypeObject *)raised)->tp_name, "_DeadlockError") != 0) return false;
    PyErr_Clear();
    return true;
}

static bool tt_py_announce(tt_py_file *files, tt_py_file *f) {
    if (f->announced) return true;
    f->announced = true;
    for (int k = 0; k < f->shown; k++) {
        tt_py_file *shown = tt_py_reached(files, f, k);
        if (!shown->module || shown->announced) continue;
        PyObject *made = PyImport_ImportModule(shown->name);
        if (!made && !tt_py_shown_by_another_thread()) return f->announced = false;
        Py_XDECREF(made);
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

typedef struct {
    PyObject *module;
    const char *file;
} tt_py_written_in;

static bool tt_py_manage(PyObject **func, bool gives) {
    PyObject *plain = *func;
    *func = tt_py_managed(plain, gives);
    Py_XDECREF(plain);
    return *func != NULL;
}

static bool tt_py_functions_made(PyMethodDef *rows, const tt_py_written_in *homes, PyObject **made, size_t n) {
    for (size_t k = 0; k < n; k++) {
        PyObject *name = PyUnicode_FromString(homes[k].file);
        made[k] = name ? PyCFunction_NewEx(&rows[k], homes[k].module, name) : NULL;
        Py_XDECREF(name);
        if (!made[k]) return false;
    }
    return true;
}
