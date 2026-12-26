typedef struct {
    PyObject *from, *key, *item;
    Py_ssize_t size, at, pos;
    bool failed;
} tt_py_walk;

static tt_py_walk tt_py_walk_of(PyObject *o) {
    return (tt_py_walk){.from = o, .size = PyDict_Check(o) ? PyDict_GET_SIZE(o) : PySequence_Fast_GET_SIZE(o)};
}

static void tt_py_walk_stop(tt_py_walk *w) {
    w->failed = true;
    Py_CLEAR(w->key);
    Py_CLEAR(w->item);
}

static bool tt_py_walk_broken(tt_py_walk *w, const char *said) {
    PyErr_SetString(PyExc_RuntimeError, said);
    w->failed = true;
    return false;
}

static bool tt_py_next_item(tt_py_walk *w) {
    if (w->failed) return false;
    Py_CLEAR(w->item);
    if (PySequence_Fast_GET_SIZE(w->from) != w->size)
        return tt_py_walk_broken(w, "list changed size during iteration");
    if (w->at == w->size) return false;
    w->item = Py_NewRef(PySequence_Fast_GET_ITEM(w->from, w->at));
    w->at++;
    return true;
}

static bool tt_py_next_pair(tt_py_walk *w) {
    PyObject *key, *item;
    if (w->failed) return false;
    Py_CLEAR(w->key);
    Py_CLEAR(w->item);
    if (PyDict_GET_SIZE(w->from) != w->size)
        return tt_py_walk_broken(w, "dictionary changed size during iteration");
    bool more = PyDict_Next(w->from, &w->pos, &key, &item);
    if (more != (w->at < w->size)) return tt_py_walk_broken(w, "dictionary keys changed during iteration");
    if (!more) return false;
    w->key = Py_NewRef(key);
    w->item = Py_NewRef(item);
    w->at++;
    return true;
}
