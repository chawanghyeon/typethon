typedef struct {
    PyObject *from, *key, *item, *ordered;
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
    Py_CLEAR(w->ordered);
}

static bool tt_py_walk_broken(tt_py_walk *w, const char *said) {
    if (!PyErr_Occurred()) PyErr_SetString(PyExc_RuntimeError, said);
    tt_py_walk_stop(w);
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

static bool tt_py_next_ordered(tt_py_walk *w) {
    if (!w->ordered) w->ordered = PyODict_Type.tp_iter(w->from);
    w->key = w->ordered ? PyIter_Next(w->ordered) : NULL;
    w->item = w->key ? Py_XNewRef(PyDict_GetItemWithError(w->from, w->key)) : NULL;
    if (PyErr_Occurred() || (w->key != NULL) != (w->at < w->size) || (w->key && !w->item))
        return tt_py_walk_broken(w, "dictionary keys changed during iteration");
    if (!w->key) Py_CLEAR(w->ordered);
    w->at += w->key != NULL;
    return w->key != NULL;
}

static bool tt_py_next_pair(tt_py_walk *w) {
    PyObject *key, *item;
    if (w->failed) return false;
    Py_CLEAR(w->key);
    Py_CLEAR(w->item);
    if (PyDict_GET_SIZE(w->from) != w->size)
        return tt_py_walk_broken(w, "dictionary changed size during iteration");
    if (PyODict_Check(w->from)) return tt_py_next_ordered(w);
    bool more = PyDict_Next(w->from, &w->pos, &key, &item);
    if (more != (w->at < w->size)) return tt_py_walk_broken(w, "dictionary keys changed during iteration");
    if (!more) return false;
    w->key = Py_NewRef(key);
    w->item = Py_NewRef(item);
    w->at++;
    return true;
}

static PyObject *tt_py_pairs_of(PyObject *o) {
    PyObject *key, *item, *pairs = PyTuple_New(2 * PyDict_GET_SIZE(o));
    Py_ssize_t pos = 0;
    for (Py_ssize_t i = 0; pairs && i < PyTuple_GET_SIZE(pairs) && PyDict_Next(o, &pos, &key, &item); i += 2) {
        PyTuple_SET_ITEM(pairs, i, Py_NewRef(key));
        PyTuple_SET_ITEM(pairs, i + 1, Py_NewRef(item));
    }
    return pairs;
}

static PyObject *tt_py_items_of(PyObject *o) {
    if (PyByteArray_Check(o)) return PyBytes_FromStringAndSize(PyByteArray_AS_STRING(o), PyByteArray_GET_SIZE(o));
    if (PyTuple_Check(o)) return Py_NewRef(o);
    if (PyDict_Check(o)) return tt_py_pairs_of(o);
    if (PyList_Check(o)) return PyList_AsTuple(o);
    if (!PyAnySet_Check(o)) return PyTuple_New(0);
    PyObject *each = PySet_Type.tp_iter(o), *items = each ? PySequence_Tuple(each) : NULL;
    Py_XDECREF(each);
    return items;
}

static bool tt_py_same_items(PyObject *a, PyObject *b) {
    if (PyBytes_Check(a))
        return PyBytes_GET_SIZE(a) == PyBytes_GET_SIZE(b) &&
               memcmp(PyBytes_AS_STRING(a), PyBytes_AS_STRING(b), (size_t)PyBytes_GET_SIZE(a)) == 0;
    Py_ssize_t n = PyTuple_GET_SIZE(a);
    bool same = n == PyTuple_GET_SIZE(b);
    for (Py_ssize_t i = 0; same && i < n; i++) same = PyTuple_GET_ITEM(a, i) == PyTuple_GET_ITEM(b, i);
    return same;
}

static bool tt_py_same_number(PyTypeObject *kind, PyObject *a, PyObject *b) {
    PyObject *same = kind->tp_richcompare(a, b, Py_EQ);
    Py_XDECREF(same);
    return same == Py_True;
}

static bool tt_py_one_nan;

static PyObject *tt_py_float_of(double v) {
    static PyObject *nan;
    if (v == v || !tt_py_one_nan) return PyFloat_FromDouble(v);
    if (!nan) nan = PyFloat_FromDouble(v);
    return Py_XNewRef(nan);
}

static bool tt_py_is_value(PyObject *o) {
    hashfunc hash = Py_TYPE(o)->tp_hash;
    return hash && hash != PyObject_HashNotImplemented && hash != PyBaseObject_Type.tp_hash;
}

static bool tt_py_never_equal(PyObject *o) {
    if (PyUnicode_Check(o) || PyLong_Check(o)) return false;
    if (PyTuple_Check(o)) {
        Py_ssize_t i = 0;
        while (i < PyTuple_GET_SIZE(o) && !tt_py_never_equal(PyTuple_GET_ITEM(o, i))) i++;
        return i < PyTuple_GET_SIZE(o);
    }
    PyErr_Clear();
    PyObject *itself = PyObject_RichCompare(o, o, Py_EQ);
    PyErr_Clear();
    Py_XDECREF(itself);
    return itself != Py_True;
}

static bool tt_py_same_value(PyObject *a, PyObject *b) {
    bool same = PyObject_RichCompareBool(a, b, Py_EQ) == 1 || (tt_py_never_equal(a) && tt_py_never_equal(b));
    PyObject *x = same ? PyObject_Repr(a) : NULL, *y = x ? PyObject_Repr(b) : NULL;
    same = y && PyUnicode_Compare(x, y) == 0;
    Py_XDECREF(x);
    Py_XDECREF(y);
    PyErr_Clear();
    return same;
}

static PyObject *tt_py_state_of(PyObject *o) {
    PyObject *told = PyObject_CallMethod(o, "__reduce_ex__", "i", 4);
    PyObject *state = told && PyTuple_Check(told) && PyTuple_GET_SIZE(told) == 2 ? PyTuple_GET_ITEM(told, 1) : NULL;
    Py_XINCREF(state);
    Py_XDECREF(told);
    return state;
}

static bool tt_py_same_state(PyObject *was, PyObject *now) {
    if (!PyObject_TypeCheck(was, Py_TYPE(now))) return false;
    PyObject *x = tt_py_state_of(was), *y = x ? tt_py_state_of(now) : NULL;
    bool same = y && PyObject_RichCompareBool(x, y, Py_EQ) == 1;
    Py_XDECREF(x);
    Py_XDECREF(y);
    PyErr_Clear();
    return same;
}

static bool tt_py_alike(PyObject *was, PyObject *now) {
    if (was == now) return true;
    if (PyUnicode_Check(was) && PyUnicode_Check(now)) return PyUnicode_Compare(was, now) == 0;
    if (PyLong_Check(was) && PyLong_CheckExact(now) && !PyBool_Check(was)) return tt_py_same_number(&PyLong_Type, was, now);
    if (PyLong_Check(was) && PyFloat_CheckExact(now) && !PyBool_Check(was))
        return tt_py_same_number(&PyFloat_Type, now, was);
    if (PyFloat_Check(was) && PyFloat_Check(now)) {
        double a = PyFloat_AS_DOUBLE(was), b = PyFloat_AS_DOUBLE(now);
        return memcmp(&a, &b, sizeof a) == 0;
    }
    if (PyBytes_Check(was) && PyBytes_Check(now)) return tt_py_same_items(was, now);
    bool tuples = PyTuple_CheckExact(was) && PyTuple_CheckExact(now);
    if (!tuples && !(PyList_CheckExact(was) && PyList_CheckExact(now)))
        return tt_py_is_value(now) &&
               (Py_IS_TYPE(was, Py_TYPE(now)) ? tt_py_same_value(was, now) : tt_py_same_state(was, now));
    bool alike = PySequence_Fast_GET_SIZE(was) == PySequence_Fast_GET_SIZE(now);
    for (Py_ssize_t i = 0; alike && i < PySequence_Fast_GET_SIZE(was); i++)
        alike = tt_py_alike(PySequence_Fast_GET_ITEM(was, i), PySequence_Fast_GET_ITEM(now, i));
    return alike;
}

static PyObject *tt_py_plain_of(PyObject *item) {
    if (PyUnicode_Check(item)) return PyUnicode_FromObject(item);
    if (PyLong_Check(item) && !PyLong_CheckExact(item) && !PyBool_Check(item))
        return PyLong_Type.tp_as_number->nb_int(item);
    return Py_NewRef(item);
}

static void tt_py_wait(PyObject *waiting, PyObject *item) {
    PyObject *plain = tt_py_plain_of(item), *held = plain ? PyDict_GetItemWithError(waiting, plain) : NULL;
    PyObject *fresh = plain && !held && !PyErr_Occurred() ? PyList_New(0) : NULL;
    if (fresh && PyDict_SetItem(waiting, plain, fresh) == 0) held = fresh;
    if (held) PyList_Append(held, item);
    Py_XDECREF(fresh);
    Py_XDECREF(plain);
    PyErr_Clear();
}

static PyObject *tt_py_waited(PyObject *waiting, PyObject *now) {
    PyObject *held = PyDict_GetItemWithError(waiting, now), *found = NULL;
    PyErr_Clear();
    Py_ssize_t n = held ? PyList_GET_SIZE(held) : 0;
    for (Py_ssize_t i = n - 1; !found && i >= 0 && i > n - 9; i--) {
        if (!tt_py_alike(PyList_GET_ITEM(held, i), now)) continue;
        found = Py_NewRef(PyList_GET_ITEM(held, i));
        if (PySequence_DelItem(held, i) < 0) PyErr_Clear();
    }
    return found;
}

static bool tt_py_keep_item(PyObject *made, Py_ssize_t i, PyObject *old) {
    bool same = tt_py_alike(old, PyList_GET_ITEM(made, i));
    if (same) PyList_SetItem(made, i, Py_NewRef(old));
    return same;
}

static void tt_py_keep_moved(PyObject *made, PyObject *was, Py_ssize_t first, Py_ssize_t last, Py_ssize_t end) {
    PyObject *waiting = first < last && first < end ? PyDict_New() : NULL;
    for (Py_ssize_t i = last; waiting && i > first; i--) tt_py_wait(waiting, PyTuple_GET_ITEM(was, i - 1));
    for (Py_ssize_t i = first; waiting && i < end; i++) {
        PyObject *old = tt_py_waited(waiting, PyList_GET_ITEM(made, i));
        if (old) PyList_SetItem(made, i, old);
    }
    Py_XDECREF(waiting);
    PyErr_Clear();
}

static bool tt_py_refill_list(PyObject *o, PyObject *made, PyObject *was) {
    Py_ssize_t first = 0, last = PyTuple_GET_SIZE(was), end = made ? PyList_GET_SIZE(made) : 0;
    while (first < last && first < end && tt_py_keep_item(made, first, PyTuple_GET_ITEM(was, first))) first++;
    while (first < last && first < end && tt_py_keep_item(made, end - 1, PyTuple_GET_ITEM(was, last - 1))) last--, end--;
    if (made) tt_py_keep_moved(made, was, first, last, end);
    bool ok = made && PyList_SetSlice(o, 0, PyList_GET_SIZE(o), made) == 0;
    Py_XDECREF(made);
    return ok;
}

static bool tt_py_replaced(PyObject *was, PyObject *now) {
    if (!PyTuple_CheckExact(was) || !PyTuple_CheckExact(now))
        return !PyLong_Check(was) && !PyFloat_Check(was) && tt_py_is_value(now) &&
               PyObject_TypeCheck(was, Py_TYPE(now)) && !tt_py_alike(was, now);
    Py_ssize_t i = 0, n = Py_MIN(PyTuple_GET_SIZE(was), PyTuple_GET_SIZE(now));
    while (i < n && !tt_py_replaced(PyTuple_GET_ITEM(was, i), PyTuple_GET_ITEM(now, i))) i++;
    return i < n;
}

static int tt_py_same_key(PyObject *was, PyObject *now) {
    if (tt_py_alike(was, now)) return 1;
    int same = PyUnicode_Check(was) ? 0 : PyObject_RichCompareBool(was, now, Py_EQ);
    return same == 1 && tt_py_replaced(was, now) ? 0 : same;
}

static PyObject *tt_py_found_in(PyObject *items) {
    PyObject *found = PyDict_New();
    bool ok = found != NULL;
    for (Py_ssize_t left = PyTuple_GET_SIZE(items); ok && left > 0; left--)
        ok = PyDict_SetItem(found, PyTuple_GET_ITEM(items, left - 1), PyTuple_GET_ITEM(items, left - 1)) == 0;
    if (!ok) Py_CLEAR(found);
    return found;
}

static int tt_py_same_member(PyObject **found, PyObject *added, PyObject *item) {
    if (PyUnicode_Check(item) || PyLong_Check(item) || PyFloat_Check(item) || PyBytes_Check(item)) return 1;
    if (!*found && !(*found = tt_py_found_in(added))) return -1;
    PyObject *now = PyDict_GetItemWithError(*found, item);
    return now ? !tt_py_replaced(item, now) : PyErr_Occurred() ? -1 : 1;
}

static bool tt_py_refill_dict(PyObject *o, PyObject *made, PyObject *was) {
    if (!made) return false;
    tt_py_walk w = tt_py_walk_of(made);
    bool more = tt_py_next_pair(&w), ok = true;
    for (Py_ssize_t i = 0; ok && i < PyTuple_GET_SIZE(was); i += 2) {
        PyObject *key = PyTuple_GET_ITEM(was, i), *item = PyTuple_GET_ITEM(was, i + 1);
        int stays = more ? tt_py_same_key(key, w.key) : 0;
        if (stays == 1) {
            ok = tt_py_alike(item, w.item) || PyDict_SetItem(o, key, w.item) == 0;
            more = tt_py_next_pair(&w);
        } else {
            ok = stays == 0 && PyDict_DelItem(o, key) == 0;
        }
    }
    for (; ok && more; more = tt_py_next_pair(&w)) ok = PyDict_SetItem(o, w.key, w.item) == 0;
    tt_py_walk_stop(&w);
    Py_DECREF(made);
    return ok;
}

static bool tt_py_discard_alike(PyObject *made, PyObject *added, PyObject *item) {
    bool found = false;
    for (Py_ssize_t i = 0; !found && i < PyTuple_GET_SIZE(added); i++) {
        PyObject *now = PyTuple_GET_ITEM(added, i);
        found = tt_py_alike(item, now) && PySet_Discard(made, now) == 1;
    }
    return found;
}

static bool tt_py_change_set(PyObject *o, PyObject *made, PyObject *was) {
    PyObject *added = made ? tt_py_items_of(made) : NULL, *found = NULL;
    bool ok = added != NULL;
    for (Py_ssize_t i = 0; ok && i < PyTuple_GET_SIZE(was); i++) {
        PyObject *item = PyTuple_GET_ITEM(was, i), *plain = tt_py_plain_of(item);
        int stays = plain ? tt_py_same_member(&found, added, item) : -1;
        if (stays == 1) stays = PySet_Discard(made, plain);
        Py_XDECREF(plain);
        if (stays == 0 && tt_py_never_equal(item)) stays = tt_py_discard_alike(made, added, item);
        ok = stays == 1 || (stays == 0 && PySet_Discard(o, item) >= 0);
    }
    for (Py_ssize_t i = 0; ok && i < PyTuple_GET_SIZE(added); i++) {
        PyObject *item = PyTuple_GET_ITEM(added, i);
        int fresh = PySet_Contains(made, item);
        ok = fresh == 0 || (fresh == 1 && PySet_Add(o, item) == 0);
    }
    Py_XDECREF(found);
    Py_XDECREF(added);
    Py_XDECREF(made);
    return ok;
}
