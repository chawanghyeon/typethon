static bool tt_py_name_is(PyObject *key, const char *name) {
    Py_ssize_t n;
    const char *given = PyUnicode_AsUTF8AndSize(key, &n);
    if (!given) PyErr_Clear();
    return given && strlen(name) == (size_t)n && memcmp(given, name, (size_t)n) == 0;
}

typedef struct {
    const char *fn;
    const char *const *names;
    Py_ssize_t n, required, self, positional;
    const char *kinds, *bound;
} tt_py_sig;

static Py_ssize_t tt_py_packed(const tt_py_sig *sig, char kind) {
    const char *star = strchr(sig->kinds, kind);
    return star ? star - sig->kinds : -1;
}

static Py_ssize_t tt_py_index(const tt_py_sig *sig, PyObject *key) {
    for (Py_ssize_t i = 0; i < sig->n; i++)
        if (!strchr("*&-", sig->kinds[i]) && tt_py_name_is(key, sig->names[i])) return i;
    return -1;
}

static void tt_py_too_many(const tt_py_sig *sig, Py_ssize_t nargs, PyObject **given) {
    Py_ssize_t n = sig->positional + sig->self, required = sig->required + sig->self, named = 0;
    for (Py_ssize_t i = 0; i < sig->n; i++) named += given[i] && (sig->kinds[i] == 'K' || sig->kinds[i] == 'k');
    nargs += sig->self;
    char beside[96] = "";
    if (named)
        snprintf(beside, sizeof beside, " positional argument%s (and %zd keyword-only argument%s)",
                 nargs == 1 ? "" : "s", named, named == 1 ? "" : "s");
    const char *was = nargs == 1 && !named ? "was" : "were";
    if (required < n)
        PyErr_Format(PyExc_TypeError, "%s() takes from %zd to %zd positional arguments but %zd%s %s given", sig->fn,
                     required, n, nargs, beside, was);
    else
        PyErr_Format(PyExc_TypeError, "%s() takes %zd positional argument%s but %zd%s %s given", sig->fn, n,
                     n == 1 ? "" : "s", nargs, beside, was);
}

static int tt_py_missing(const tt_py_sig *sig, char kind, PyObject **given) {
    PyObject *list = PyList_New(0);
    if (!list) return 0;
    for (Py_ssize_t i = 0; i < sig->n; i++) {
        if (given[i] || sig->kinds[i] != kind) continue;
        PyObject *name = PyUnicode_FromFormat("'%s'", sig->names[i]);
        if (!name || PyList_Append(list, name) < 0) {
            Py_XDECREF(name);
            Py_DECREF(list);
            return 0;
        }
        Py_DECREF(name);
    }
    Py_ssize_t k = PyList_Size(list);
    if (k == 0) {
        Py_DECREF(list);
        return 1;
    }
    PyObject *last = PySequence_GetItem(list, k - 1);
    PyObject *text;
    if (k == 1) {
        text = Py_XNewRef(last);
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
        PyErr_Format(PyExc_TypeError, "%s() missing %zd required %s argument%s: %U", sig->fn, k,
                     kind == 'K' ? "keyword-only" : "positional", k == 1 ? "" : "s", text);
    Py_XDECREF(text);
    Py_XDECREF(last);
    Py_DECREF(list);
    return 0;
}

static int tt_py_keyword(const tt_py_sig *sig, Py_ssize_t nargs, PyObject *key, PyObject *value, PyObject **given) {
    if (!PyUnicode_Check(key)) {
        PyErr_SetString(PyExc_TypeError, "keywords must be strings");
        return 0;
    }
    Py_ssize_t i = tt_py_index(sig, key);
    Py_ssize_t named = tt_py_packed(sig, '&');
    if (sig->self && tt_py_name_is(key, sig->bound)) {
        PyErr_Format(PyExc_TypeError, "%s() got multiple values for argument '%s'", sig->fn, sig->bound);
        return 0;
    }
    if (i < 0 && named >= 0) return PyDict_SetItem(given[named], key, value) == 0;
    if (i < 0) {
        PyErr_Format(PyExc_TypeError, "%s() got an unexpected keyword argument '%U'", sig->fn, key);
        return 0;
    }
    if ((i < nargs && i < sig->positional) || given[i]) {
        PyErr_Format(PyExc_TypeError, "%s() got multiple values for argument '%s'", sig->fn, sig->names[i]);
        return 0;
    }
    given[i] = value;
    return 1;
}

static int tt_py_positional(const tt_py_sig *sig, PyObject *const *args, Py_ssize_t nargs, PyObject **given) {
    for (Py_ssize_t i = 0; i < sig->n; i++) given[i] = i < nargs && i < sig->positional ? args[i] : NULL;
    Py_ssize_t packed = tt_py_packed(sig, '*'), named = tt_py_packed(sig, '&');
    if (named >= 0 && !(given[named] = PyDict_New())) return 0;
    if (packed < 0) return 1;
    Py_ssize_t extra = nargs > sig->positional ? nargs - sig->positional : 0;
    PyObject *rest = PyTuple_New(extra);
    if (!rest) {
        if (named >= 0) Py_CLEAR(given[named]);
        return 0;
    }
    for (Py_ssize_t i = 0; i < extra; i++) PyTuple_SET_ITEM(rest, i, Py_NewRef(args[sig->positional + i]));
    given[packed] = rest;
    return 1;
}

static int tt_py_bound(const tt_py_sig *sig, Py_ssize_t nargs, PyObject **given) {
    if (nargs > sig->positional && tt_py_packed(sig, '*') < 0) {
        tt_py_too_many(sig, nargs, given);
        return 0;
    }
    return tt_py_missing(sig, 'P', given) && tt_py_missing(sig, 'K', given);
}

static int tt_py_done(const tt_py_sig *sig, int ok, Py_ssize_t nargs, PyObject **given) {
    ok = ok && tt_py_bound(sig, nargs, given);
    for (Py_ssize_t i = 0; !ok && i < sig->n; i++)
        if (sig->kinds[i] == '*' || sig->kinds[i] == '&') Py_CLEAR(given[i]);
    return ok;
}

static int tt_py_bind(const tt_py_sig *sig, PyObject *const *args, Py_ssize_t nargs, PyObject *kwnames,
                      PyObject **given) {
    if (!tt_py_positional(sig, args, nargs, given)) return 0;
    Py_ssize_t nkw = kwnames ? PyTuple_GET_SIZE(kwnames) : 0;
    int ok = 1;
    for (Py_ssize_t k = 0; ok && k < nkw; k++)
        ok = tt_py_keyword(sig, nargs, PyTuple_GET_ITEM(kwnames, k), args[nargs + k], given);
    return tt_py_done(sig, ok, nargs, given);
}

static int tt_py_bind_dict(const tt_py_sig *sig, PyObject *args, PyObject *kw, PyObject **given) {
    if (!tt_py_positional(sig, ((PyTupleObject *)args)->ob_item, PyTuple_GET_SIZE(args), given)) return 0;
    tt_py_walk w = kw ? tt_py_walk_of(kw) : (tt_py_walk){0};
    int ok = 1;
    while (ok && kw && tt_py_next_pair(&w)) ok = tt_py_keyword(sig, PyTuple_GET_SIZE(args), w.key, w.item, given);
    tt_py_walk_stop(&w);
    return tt_py_done(sig, ok, PyTuple_GET_SIZE(args), given);
}

static bool tt_py_no_arguments(PyTypeObject *type, PyObject *args, PyObject *kw) {
    if (!PyTuple_GET_SIZE(args) && !(kw && PyDict_Size(kw))) return true;
    PyErr_Format(PyExc_TypeError, "%s() takes no arguments", type->tp_name);
    return false;
}

typedef struct {
    PyObject *o;
    const char *name;
} tt_py_changed;

typedef struct tt_py_at {
    const struct tt_py_at *up;
    const char *fn, *name, *step;
    Py_ssize_t item;
    PyObject *key;
    bool or_none, exact;
    const tt_py_changed *changed;
} tt_py_at;

static PyObject *tt_py_name_of(PyObject *called) {
    PyObject *name = PyObject_GetAttrString(called, "__qualname__");
    if (!name) PyErr_Clear();
    PyObject *shown = PyUnicode_FromFormat(name ? "%S()" : "%R", name ? name : called);
    Py_XDECREF(name);
    return shown;
}

static PyObject *tt_py_result_of(PyObject *called) {
    PyObject *name = tt_py_name_of(called), *where = name ? PyUnicode_FromFormat("result of %U", name) : NULL;
    Py_XDECREF(name);
    return where;
}

static PyObject *tt_py_where(const tt_py_at *at) {
    if (!at->up && at->key) return tt_py_result_of(at->key);
    if (!at->up) return at->fn ? PyUnicode_FromFormat("%s() argument '%s'", at->fn, at->name)
                               : PyUnicode_FromString(at->name);
    PyObject *up = tt_py_where(at->up);
    if (!up) return NULL;
    PyObject *r = at->key ? PyUnicode_FromFormat("%U %s %R", up, at->step, at->key)
                          : PyUnicode_FromFormat("%U item %zd", up, at->item);
    Py_DECREF(up);
    return r;
}

static const tt_py_at *tt_py_root(const tt_py_at *at) {
    while (at->up) at = at->up;
    return at;
}

static bool tt_py_strict(const tt_py_at *at) { return tt_py_root(at)->exact; }

static PyObject *tt_py_edit(const tt_py_at *at, const char *expected, PyObject *got) {
    static const char *const makers[] = {"int",   "float", "str",     "bytes", "list",    "dict",     "set",
                                         "tuple", "bool",  "Decimal", "Path",  "PurePath", "Fraction", "frozenset"};
    if (!tt_py_strict(at)) return PyUnicode_FromString("");
    const char *kept = tt_py_root(at)->key ? "the type in the Callable" : "the type written for it";
    bool made = strstr(expected, " | ") == NULL && PyUnicode_CompareWithASCIIString(got, "NoneType") != 0;
    size_t n = strcspn(expected, "[");
    for (size_t i = 0; made && i < sizeof makers / sizeof *makers; i++)
        if (strlen(makers[i]) == n && memcmp(makers[i], expected, n) == 0)
            return PyUnicode_FromFormat("; write %s(...) around it, or change %s", makers[i], kept);
    return PyUnicode_FromFormat("; change what it returns, or %s", kept);
}

static int tt_py_fail(const tt_py_at *at, const char *expected, PyObject *got) {
    PyObject *where = tt_py_where(at), *edit = where && got ? tt_py_edit(at, expected, got) : NULL;
    if (edit)
        PyErr_Format(PyExc_TypeError, "%U must be %s%s, not %U%U", where, expected, at->or_none ? " | None" : "", got,
                     edit);
    Py_XDECREF(edit);
    Py_XDECREF(where);
    Py_XDECREF(got);
    return 0;
}

static int tt_py_wrong(const tt_py_at *at, const char *expected, PyObject *o) {
    return tt_py_fail(at, expected, PyUnicode_FromFormat("%.200s", Py_TYPE(o)->tp_name));
}

static int tt_py_unlike(const tt_py_at *at, const char *expected, PyObject *o, const char *why) {
    return tt_py_fail(at, expected, PyUnicode_FromFormat("%.200s %s", Py_TYPE(o)->tp_name, why));
}

static int tt_py_apart(const tt_py_at *at, PyObject *o) {
    const tt_py_at *root = tt_py_root(at);
    const tt_py_changed *c = root->changed;
    while (c && c->name && c->o != o && strcmp(c->name, root->name) != 0) c++;
    if (!c || !c->name || strcmp(c->name, root->name) == 0) return 1;
    PyObject *where = tt_py_where(at);
    if (where)
        PyErr_Format(PyExc_RuntimeError, "%U is the same %.200s as '%s', which %s() changes; pass a copy for one of them",
                     where, Py_TYPE(o)->tp_name, c->name, root->fn);
    Py_XDECREF(where);
    return 0;
}

static tt_py_walk tt_py_walk_in(const tt_py_at *at, PyObject *o) {
    tt_py_walk w = tt_py_walk_of(o);
    w.failed = !tt_py_apart(at, o);
    return w;
}

static int tt_py_unordered(const tt_py_at *at, const char *expected, PyObject *o) {
    return PyODict_Check(o) ? tt_py_wrong(at, expected, o) : 1;
}

static int tt_py_tuple_of(const tt_py_at *at, const char *expected, PyObject *o, Py_ssize_t n) {
    if (!PyTuple_Check(o)) return tt_py_wrong(at, expected, o);
    if (PyTuple_GET_SIZE(o) == n) return 1;
    return tt_py_fail(at, expected, PyUnicode_FromFormat("tuple of length %zd", PyTuple_GET_SIZE(o)));
}

#define TT_PY_KIND(KIND, at, o) (KIND##_CheckExact(o) || (KIND##_Check(o) && !tt_py_strict(at)))

static int tt_py_int(const tt_py_at *at, PyObject *o, int64_t *out) {
    if (!TT_PY_KIND(PyLong, at, o)) return tt_py_wrong(at, "int", o);
    long long v = PyLong_AsLongLong(o);
    if (v == -1 && PyErr_Occurred()) return 0;
    *out = v;
    return 1;
}

static int tt_py_float(const tt_py_at *at, PyObject *o, double *out) {
    if (!TT_PY_KIND(PyFloat, at, o) && (!PyLong_Check(o) || tt_py_strict(at))) return tt_py_wrong(at, "float", o);
    double v = PyFloat_Check(o) ? PyFloat_AS_DOUBLE(o) : PyLong_AsDouble(o);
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
    if (!TT_PY_KIND(PyUnicode, at, o)) return tt_py_wrong(at, "str", o);
    Py_ssize_t n;
    const char *p = PyUnicode_AsUTF8AndSize(o, &n);
    if (!p) return 0;
    *out = tt_str_known(p, n, PyUnicode_GET_LENGTH(o));
    return 1;
}

static int tt_py_other(const tt_py_at *at, const char *expected, PyObject *o) {
    PyObject *where = tt_py_where(at);
    const char *none = at->or_none ? " | None" : "";
    if (where) PyErr_Format(PyExc_ValueError, "%U must be %s%s, not %R", where, expected, none, o);
    Py_XDECREF(where);
    return 0;
}

static int tt_py_literal_int(const tt_py_at *at, PyObject *o, int64_t *out, const char *expected,
                             const int64_t *values, int n) {
    if (!tt_py_int(at, o, out)) return 0;
    for (int i = 0; i < n; i++)
        if (*out == values[i]) return 1;
    return tt_py_other(at, expected, o);
}

static int tt_py_literal_str(const tt_py_at *at, PyObject *o, tt_str *out, const char *expected,
                             const char *const *values, const int64_t *sizes, int n) {
    if (!TT_PY_KIND(PyUnicode, at, o)) return tt_py_wrong(at, expected, o);
    Py_ssize_t size;
    const char *p = PyUnicode_AsUTF8AndSize(o, &size);
    if (!p) return 0;
    for (int i = 0; i < n; i++)
        if (size == sizes[i] && memcmp(p, values[i], (size_t)size) == 0) return tt_py_str(at, o, out);
    return tt_py_other(at, expected, o);
}

static bool tt_py_normal_path(const char *p, Py_ssize_t n) {
    if (n == 1 && *p == '.') return true;
    Py_ssize_t i = 0;
    while (i < n && i < 2 && p[i] == '/') i++;
    if (i && i == n) return true;
    for (Py_ssize_t end = i; i <= n; i = end + 1) {
        for (end = i; end < n && p[end] != '/';) end++;
        if (end == i || (end == i + 1 && p[i] == '.')) return false;
    }
    return true;
}

static PyObject *tt_py_twin(const char *module, const char *name) {
    PyObject *from = PyImport_ImportModule(module), *cls = from ? PyObject_GetAttrString(from, name) : NULL;
    Py_XDECREF(from);
    return cls;
}

static int tt_py_path_of(const tt_py_at *at, PyObject *o, tt_str *out) {
    static PyObject *windows;
    if (PyUnicode_Check(o)) return tt_py_str(at, o, out);
    if (!windows && !(windows = tt_py_twin("pathlib", "PureWindowsPath"))) return 0;
    if (PyObject_TypeCheck(o, (PyTypeObject *)windows)) return tt_py_wrong(at, "PurePosixPath", o);
    PyObject *s = PyObject_Str(o);
    Py_ssize_t n;
    const char *p = s ? PyUnicode_AsUTF8AndSize(s, &n) : NULL;
    int ok = p && (tt_py_normal_path(p, n) || tt_py_unlike(at, "Path", o, "with a text no Path has"));
    ok = ok && tt_py_str(at, s, out);
    Py_XDECREF(s);
    return ok;
}

static bool tt_py_is_text_class(PyObject *o, PyObject *cls, const char *made) {
    return PyObject_TypeCheck(o, (PyTypeObject *)cls) && strcmp(Py_TYPE(o)->tp_name, made) == 0;
}

static PyObject *tt_py_made_of_text(PyObject *type, const tt_str *v) {
    PyObject *s = PyUnicode_DecodeUTF8(v->ptr, v->len, NULL);
    PyObject *made = s ? PyObject_CallOneArg(type, s) : NULL;
    Py_XDECREF(s);
    return made;
}

static int tt_py_bytes(const tt_py_at *at, PyObject *o, tt_bytes *out) {
    if (!TT_PY_KIND(PyBytes, at, o)) return tt_py_wrong(at, "bytes", o);
    *out = tt_bytes_new(PyBytes_AS_STRING(o), PyBytes_GET_SIZE(o));
    return 1;
}

static void tt_py_moved(const tt_py_at *at, const char *why) {
    PyObject *where = tt_py_where(at);
    if (where)
        PyErr_Format(PyExc_RuntimeError, "Python code changed %U during the call, which %s; "
                     "change it before or after the call", where, why);
    Py_XDECREF(where);
}

static bool tt_py_untouched(const tt_py_at *at, PyObject *now, PyObject *was) {
    bool same = now && tt_py_same_items(now, was);
    if (now && !same) tt_py_moved(at, "changes it too");
    Py_XDECREF(now);
    return same;
}

static PyObject *tt_py_unwritten(tt_py_held raised) {
    PyObject *now = tt_py_fetched(), *was = NULL;
    tt_py_unhold(raised);
    if (PyErr_Occurred()) was = tt_py_fetched();
    if (was) PyException_SetContext(now, was);
    tt_py_again(now);
    Py_DECREF(now);
    return NULL;
}
