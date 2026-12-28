typedef struct {
    const char *name;
    PyObject **place;
} tt_py_kept;

typedef struct {
    PyObject *globals;
    const tt_py_kept *kept;
    const char *late;
} tt_py_room;

typedef struct {
    const char *source;
    tt_py_room *room;
    PyMethodDef call;
    PyObject *make, *given;
} tt_py_shell;

typedef struct {
    tt_py_object head;
    void *block, **place;
    PyObject *shell;
    int (*see)(void *block, tt_py_seer *s);
    void (*leave)(void *block);
} tt_py_closed;

static bool tt_py_room_made(tt_py_room *r, PyObject *m, const char *source, const char *const *names,
                            PyObject *const *held, size_t n) {
    PyObject *home = PyModule_GetNameObject(m), *done = NULL;
    r->globals = PyDict_New();
    bool ok = tt_py_globals(r->globals, home, NULL);
    for (size_t k = 0; ok && k < n; k++) ok = PyDict_SetItemString(r->globals, names[k], held[k]) == 0;
    if (ok) done = PyRun_String(source, Py_file_input, r->globals, r->globals);
    Py_XDECREF(done);
    Py_XDECREF(home);
    return done;
}

static bool tt_py_room_filled(tt_py_room *r) {
    bool ok = true;
    for (const tt_py_kept *k = r->kept; ok && k && k->name; k++)
        if (*k->place) ok = PyDict_SetItemString(r->globals, k->name, *k->place) == 0;
    if (!ok || !r->late) return ok;
    PyObject *done = PyRun_String(r->late, Py_file_input, r->globals, r->globals);
    Py_XDECREF(done);
    return done;
}

static bool tt_py_rooms_filled(tt_py_room *rooms, size_t n) {
    bool ok = true;
    for (size_t k = 0; ok && k < n; k++) ok = tt_py_room_filled(&rooms[k]);
    return ok;
}

static bool tt_py_shell_read(tt_py_shell *s) {
    if (s->make) return true;
    if (!tt_py_room_filled(s->room)) return false;
    PyObject *own = PyDict_New(), *done = own ? PyRun_String(s->source, Py_file_input, s->room->globals, own) : NULL;
    if (done && !s->make) s->make = Py_XNewRef(PyDict_GetItemString(own, "made__shell"));
    Py_XDECREF(done);
    Py_XDECREF(own);
    return s->make;
}

static bool tt_py_show_shell(PyObject *m, const char *name, PyObject *shell) {
    bool ok = shell && PyModule_AddObjectRef(m, name, shell) == 0;
    Py_XDECREF(shell);
    return ok;
}

static PyObject *tt_py_shell_made(tt_py_shell *s, PyObject *held) {
    tt_call kept = tt_call_aside();
    PyObject *call = tt_py_shell_read(s) ? PyCFunction_New(&s->call, held) : NULL;
    PyObject *made = call ? PyObject_CallOneArg(s->make, call) : NULL;
    Py_XDECREF(call);
    tt_call_back(kept);
    return made;
}

static void *tt_py_shell_once(tt_py_shell *s, void **origin) {
    PyObject *made = s->given ? NULL : tt_py_shell_made(s, NULL);
    if (made && !s->given) s->given = Py_NewRef(made);
    Py_XDECREF(made);
    if (s->given && !*origin) *origin = Py_NewRef(s->given);
    return Py_XNewRef(s->given);
}

static int tt_py_reach_closed(PyObject *self, tt_py_seer *s) {
    tt_py_closed *c = (tt_py_closed *)self;
    return c->see(c->block, s);
}

static int tt_py_traverse_closed(PyObject *self, visitproc visit, void *arg) {
    return tt_py_traversed(self, visit, arg, tt_py_reach_closed);
}

static int tt_py_clear_closed(PyObject *self) { return tt_py_cleared(self, tt_py_reach_closed); }

static void tt_py_leave_closed(PyObject *self) {
    tt_py_unseen(self);
    tt_py_closed *c = (tt_py_closed *)self;
    *c->place = NULL;
    tt_py_aside kept = tt_py_put_aside();
    c->leave(c->block);
    tt_py_take_back(kept);
    Py_XDECREF(c->shell);
    tt_py_free(self);
}

static PyTypeObject *tt_py_closed_type(void) {
    static PyTypeObject *type;
    static PyType_Slot slots[] = {
        {Py_tp_traverse, (void *)tt_py_traverse_closed},
        {Py_tp_clear, (void *)tt_py_clear_closed},
        {Py_tp_dealloc, (void *)tt_py_leave_closed},
        {Py_tp_free, (void *)tt_py_memory},
        {0, NULL},
    };
    static PyType_Spec spec = {"typethon.closure", sizeof(tt_py_closed), 0,
                               Py_TPFLAGS_DEFAULT | Py_TPFLAGS_HAVE_GC | Py_TPFLAGS_DISALLOW_INSTANTIATION, slots};
    if (!type) type = (PyTypeObject *)PyType_FromSpec(&spec);
    return type;
}

static tt_py_closed *tt_py_close(tt_py_closed made, int64_t *refs) {
    PyTypeObject *type = tt_py_closed_type();
    tt_py_closed *c = type ? (tt_py_closed *)tt_py_alloc(type, sizeof *c) : NULL;
    if (!c) return NULL;
    made.head = c->head;
    *c = made;
    *made.place = c;
    ++*refs;
    return (tt_py_closed *)tt_py_made(&c->head);
}

static void *tt_py_shell_around(tt_py_shell *s, tt_py_closed made, int64_t *refs) {
    tt_py_closed *c = *made.place ? (tt_py_closed *)Py_NewRef(*made.place) : tt_py_close(made, refs);
    if (!c) return NULL;
    PyObject *shell = c->shell ? PyObject_CallNoArgs(c->shell) : Py_NewRef(Py_None);
    if (shell == Py_None) {
        Py_DECREF(shell);
        shell = tt_py_shell_made(s, (PyObject *)c);
        PyObject *old = c->shell;
        c->shell = shell ? PyWeakref_NewRef(shell, NULL) : NULL;
        Py_XDECREF(old);
        if (!c->shell) Py_CLEAR(shell);
    }
    Py_DECREF(c);
    return shell;
}
