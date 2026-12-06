static int tt_py_name_is(PyObject *key, const char *name) { return PyUnicode_CompareWithASCIIString(key, name) == 0; }

static int tt_py_unexpected(const char *fn, const char *const *names, Py_ssize_t n, PyObject *key) {
    for (Py_ssize_t i = 0; i < n; i++)
        if (tt_py_name_is(key, names[i])) return 0;
    PyErr_Format(PyExc_TypeError, "%s() got an unexpected keyword argument '%U'", fn, key);
    return 1;
}

static void tt_py_too_many(const char *fn, Py_ssize_t n, Py_ssize_t required, Py_ssize_t nargs) {
    const char *was = nargs == 1 ? "was" : "were";
    if (required < n)
        PyErr_Format(PyExc_TypeError, "%s() takes from %zd to %zd positional arguments but %zd %s given", fn, required, n,
                     nargs, was);
    else
        PyErr_Format(PyExc_TypeError, "%s() takes %zd positional argument%s but %zd %s given", fn, n, n == 1 ? "" : "s",
                     nargs, was);
}

static void tt_py_missing(const char *fn, const char *const *names, Py_ssize_t required, PyObject **given) {
    PyObject *list = PyList_New(0);
    if (!list) return;
    for (Py_ssize_t i = 0; i < required; i++) {
        if (given[i]) continue;
        PyObject *name = PyUnicode_FromFormat("'%s'", names[i]);
        if (!name || PyList_Append(list, name) < 0) {
            Py_XDECREF(name);
            Py_DECREF(list);
            return;
        }
        Py_DECREF(name);
    }
    Py_ssize_t k = PyList_GET_SIZE(list);
    PyObject *last = PyList_GET_ITEM(list, k - 1);
    PyObject *text;
    if (k == 1) {
        text = Py_NewRef(last);
    } else {
        PyObject *head = PyList_GetSlice(list, 0, k - 1);
        PyObject *sep = PyUnicode_FromString(", ");
        PyObject *joined = head && sep ? PyUnicode_Join(sep, head) : NULL;
        text = joined ? PyUnicode_FromFormat(k == 2 ? "%U and %U" : "%U, and %U", joined, last) : NULL;
        Py_XDECREF(head);
        Py_XDECREF(sep);
        Py_XDECREF(joined);
    }
    if (text)
        PyErr_Format(PyExc_TypeError, "%s() missing %zd required positional argument%s: %U", fn, k, k == 1 ? "" : "s",
                     text);
    Py_XDECREF(text);
    Py_DECREF(list);
}

static int tt_py_bind(const char *fn, const char *const *names, Py_ssize_t n, Py_ssize_t required,
                      PyObject *const *args, Py_ssize_t nargs, PyObject *kwnames, PyObject **given) {
    for (Py_ssize_t i = 0; i < n; i++) given[i] = i < nargs ? args[i] : NULL;
    Py_ssize_t nkw = kwnames ? PyTuple_GET_SIZE(kwnames) : 0;
    for (Py_ssize_t k = 0; k < nkw; k++) {
        PyObject *key = PyTuple_GET_ITEM(kwnames, k);
        if (tt_py_unexpected(fn, names, n, key)) return 0;
        for (Py_ssize_t i = 0; i < n; i++) {
            if (!tt_py_name_is(key, names[i])) continue;
            if (i < nargs || given[i]) {
                PyErr_Format(PyExc_TypeError, "%s() got multiple values for argument '%s'", fn, names[i]);
                return 0;
            }
            given[i] = args[nargs + k];
        }
    }
    if (nargs > n) {
        tt_py_too_many(fn, n, required, nargs);
        return 0;
    }
    Py_ssize_t bound = 0;
    while (bound < required && given[bound]) bound++;
    if (bound == required) return 1;
    tt_py_missing(fn, names, required, given);
    return 0;
}

typedef struct tt_py_at {
    const struct tt_py_at *up;
    const char *fn, *name, *step;
    Py_ssize_t item;
    PyObject *key;
    bool or_none;
} tt_py_at;

static PyObject *tt_py_where(const tt_py_at *at) {
    if (!at->up) return PyUnicode_FromFormat("%s() argument '%s'", at->fn, at->name);
    PyObject *up = tt_py_where(at->up);
    if (!up) return NULL;
    PyObject *r = at->key ? PyUnicode_FromFormat("%U %s %R", up, at->step, at->key)
                          : PyUnicode_FromFormat("%U item %zd", up, at->item);
    Py_DECREF(up);
    return r;
}

static int tt_py_fail(const tt_py_at *at, const char *expected, PyObject *got) {
    PyObject *where = tt_py_where(at);
    if (where && got)
        PyErr_Format(PyExc_TypeError, "%U must be %s%s, not %U", where, expected, at->or_none ? " | None" : "", got);
    Py_XDECREF(where);
    Py_XDECREF(got);
    return 0;
}

static int tt_py_wrong(const tt_py_at *at, const char *expected, PyObject *o) {
    return tt_py_fail(at, expected, PyUnicode_FromFormat("%.200s", Py_TYPE(o)->tp_name));
}

static int tt_py_tuple_of(const tt_py_at *at, const char *expected, PyObject *o, Py_ssize_t n) {
    if (!PyTuple_Check(o)) return tt_py_wrong(at, expected, o);
    if (PyTuple_GET_SIZE(o) == n) return 1;
    return tt_py_fail(at, expected, PyUnicode_FromFormat("tuple of length %zd", PyTuple_GET_SIZE(o)));
}

static int tt_py_int(const tt_py_at *at, PyObject *o, int64_t *out) {
    if (!PyLong_Check(o)) return tt_py_wrong(at, "int", o);
    long long v = PyLong_AsLongLong(o);
    if (v == -1 && PyErr_Occurred()) return 0;
    *out = v;
    return 1;
}

static int tt_py_float(const tt_py_at *at, PyObject *o, double *out) {
    if (!PyFloat_Check(o) && !PyLong_Check(o)) return tt_py_wrong(at, "float", o);
    double v = PyFloat_AsDouble(o);
    if (v == -1.0 && PyErr_Occurred()) return 0;
    *out = v;
    return 1;
}

static int tt_py_bool(const tt_py_at *at, PyObject *o, bool *out) {
    if (!PyBool_Check(o)) return tt_py_wrong(at, "bool", o);
    *out = o == Py_True;
    return 1;
}

static int tt_py_str(const tt_py_at *at, PyObject *o, tt_str *out) {
    if (!PyUnicode_Check(o)) return tt_py_wrong(at, "str", o);
    Py_ssize_t n;
    const char *p = PyUnicode_AsUTF8AndSize(o, &n);
    if (!p) return 0;
    *out = tt_str_new(p, n);
    return 1;
}

static size_t tt_py_write(const char *p, size_t n) {
    Py_ssize_t used;
    PyObject *text = PyUnicode_DecodeUTF8Stateful(p, (Py_ssize_t)n, NULL, &used);
    PyObject *out = PySys_GetObject("stdout");
    if (!text || PyErr_Occurred()) {
        Py_XDECREF(text);
        return n;
    }
    bool empty = PyUnicode_GET_LENGTH(text) == 0;
    PyObject *r = out && out != Py_None && !empty ? PyObject_CallMethod(out, "write", "O", text) : NULL;
    Py_XDECREF(r);
    Py_DECREF(text);
    return (size_t)used;
}

static PyObject *tt_py_result(PyObject *r) {
    tt_out_flush();
    if (!PyErr_Occurred()) return r;
    Py_XDECREF(r);
    return NULL;
}

static PyObject **const tt_py_errors[] = {
    [TT_ASSERTION_ERROR] = &PyExc_AssertionError,
    [TT_INDEX_ERROR] = &PyExc_IndexError,
    [TT_KEY_ERROR] = &PyExc_KeyError,
    [TT_MEMORY_ERROR] = &PyExc_MemoryError,
    [TT_OVERFLOW_ERROR] = &PyExc_OverflowError,
    [TT_RECURSION_ERROR] = &PyExc_RecursionError,
    [TT_TYPE_ERROR] = &PyExc_TypeError,
    [TT_VALUE_ERROR] = &PyExc_ValueError,
    [TT_ZERO_DIVISION_ERROR] = &PyExc_ZeroDivisionError,
};

static PyObject *tt_py_from_utf8(tt_str s) { return PyUnicode_DecodeUTF8(s.ptr, s.len, "replace"); }

static PyObject *tt_py_raised(void) {
    if (tt_raised_key == TT_INT_KEY) return PyLong_FromLongLong(tt_raised_int);
    if (tt_raised_key == TT_BOOL_KEY) return PyBool_FromLong((long)tt_raised_int);
    return tt_py_from_utf8(tt_raised_key == TT_STR_KEY ? tt_raised_str : tt_raised_text);
}

static PyObject *tt_py_raise(void) {
    tt_out_flush();
    tt_unwinding = false;
    PyObject *value = tt_py_raised();
    if (value) PyErr_SetObject(*tt_py_errors[tt_raised], value);
    Py_XDECREF(value);
    return NULL;
}
