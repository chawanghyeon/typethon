#ifndef TT_PY_SET_LAYOUT
#if PY_VERSION_HEX < 0x030F0000 && !defined(Py_GIL_DISABLED)
#define TT_PY_SET_LAYOUT 1
#else
#define TT_PY_SET_LAYOUT 0
#endif
#endif

typedef struct {
    int64_t slots, fill, used, finger;
} tt_py_table;

typedef struct {
    PyObject *key;
    int64_t hash;
    bool deleted;
} tt_py_slot;

static bool tt_py_plain(PyObject *o) { return PyLong_CheckExact(o) || PyBool_Check(o); }

#if TT_PY_SET_LAYOUT
static PyObject *tt_py_set_dummy(void) {
    static PyObject *dummy;
    if (dummy) return dummy;
    PyObject *s = PySet_New(NULL), *k = PyLong_FromLong(0);
    if (s && k && PySet_Add(s, k) == 0 && PySet_Discard(s, k) == 1) {
        PySetObject *so = (PySetObject *)s;
        for (Py_ssize_t i = 0; i <= so->mask; i++)
            if (so->table[i].key && so->table[i].hash == -1) dummy = so->table[i].key;
    }
    Py_XDECREF(s);
    Py_XDECREF(k);
    if (!dummy && !PyErr_Occurred()) PyErr_SetString(PyExc_SystemError, "no deleted-slot marker in this CPython's sets");
    return dummy;
}

static tt_py_table tt_py_table_of(PyObject *o) {
    PySetObject *so = (PySetObject *)o;
    return (tt_py_table){so->fill ? so->mask + 1 : 0, so->fill, so->used, so->finger};
}

static tt_py_slot tt_py_slot_at(PyObject *o, int64_t i) {
    setentry *e = &((PySetObject *)o)->table[i];
    bool deleted = e->key && e->hash == -1;
    return (tt_py_slot){deleted ? NULL : Py_XNewRef(e->key), e->hash, deleted};
}

static bool tt_py_set_room(PyObject *o, int64_t slots, int64_t finger) {
    PySetObject *so = (PySetObject *)o;
    so->finger = finger;
    if (!slots) return true;
    setentry *table = slots > PySet_MINSIZE ? PyMem_Calloc((size_t)slots, sizeof(setentry)) : so->smalltable;
    if (!table) return PyErr_NoMemory() != NULL;
    so->table = table;
    so->mask = slots - 1;
    return true;
}

static bool tt_py_set_mark(PyObject *o, int64_t i) {
    PySetObject *so = (PySetObject *)o;
    PyObject *dummy = tt_py_set_dummy();
    if (!dummy) return false;
    so->table[i] = (setentry){dummy, -1};
    so->fill++;
    return true;
}
#else
static tt_py_table tt_py_table_of(PyObject *o) { return (tt_py_table){0}; }

static tt_py_slot tt_py_slot_at(PyObject *o, int64_t i) { return (tt_py_slot){0}; }

static bool tt_py_set_room(PyObject *o, int64_t slots, int64_t finger) { return true; }

static bool tt_py_set_mark(PyObject *o, int64_t i) { return true; }
#endif

static bool tt_py_set_put(PyObject *o, int64_t i, PyObject *key, int64_t hash) {
#if TT_PY_SET_LAYOUT
    PySetObject *so = (PySetObject *)o;
    if (!key) return false;
    so->table[i] = (setentry){key, hash};
    so->fill++;
    so->used++;
    return true;
#else
    bool added = key && PySet_Add(o, key) == 0;
    Py_XDECREF(key);
    return added;
#endif
}

static bool tt_py_refill_set(PyObject *o, PyObject *made, PyObject *was_items) {
#if TT_PY_SET_LAYOUT
    if (!made) return false;
    for (Py_ssize_t i = 0; i < PyTuple_GET_SIZE(was_items); i++) {
        PyObject *item = PyTuple_GET_ITEM(was_items, i);
        if (!PyLong_CheckExact(item) && !PyTuple_CheckExact(item)) return tt_py_change_set(o, made, was_items);
    }
    PySetObject *a = (PySetObject *)o, *b = (PySetObject *)made, was = *a;
    a->fill = b->fill;
    a->used = b->used;
    a->mask = b->mask;
    a->finger = b->finger;
    a->table = b->table == b->smalltable ? a->smalltable : b->table;
    memcpy(a->smalltable, b->smalltable, sizeof was.smalltable);
    b->fill = was.fill;
    b->used = was.used;
    b->mask = was.mask;
    b->finger = was.finger;
    b->table = was.table == a->smalltable ? b->smalltable : was.table;
    memcpy(b->smalltable, was.smalltable, sizeof was.smalltable);
    for (Py_ssize_t i = 0; a->mask == b->mask && i <= a->mask; i++) {
        setentry *now = &a->table[i], *old = &b->table[i];
        if (!now->key || !old->key || now->hash == -1 || now->hash != old->hash) continue;
        if (!tt_py_alike(old->key, now->key)) continue;
        PyObject *key = now->key;
        now->key = old->key;
        old->key = key;
    }
    Py_DECREF(made);
    return true;
#else
    return tt_py_change_set(o, made, was_items);
#endif
}
