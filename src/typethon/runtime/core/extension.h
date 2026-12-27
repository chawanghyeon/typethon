static int tt_py_name_is(PyObject *key, const char *name) { return PyUnicode_CompareWithASCIIString(key, name) == 0; }

typedef struct {
    const char *fn;
    const char *const *names;
    Py_ssize_t n, required, self, positional;
    const char *kinds;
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

static void tt_py_too_many(const tt_py_sig *sig, Py_ssize_t nargs) {
    Py_ssize_t n = sig->positional + sig->self, required = sig->required + sig->self;
    nargs += sig->self;
    const char *was = nargs == 1 ? "was" : "were";
    if (required < n)
        PyErr_Format(PyExc_TypeError, "%s() takes from %zd to %zd positional arguments but %zd %s given", sig->fn,
                     required, n, nargs, was);
    else
        PyErr_Format(PyExc_TypeError, "%s() takes %zd positional argument%s but %zd %s given", sig->fn, n,
                     n == 1 ? "" : "s", nargs, was);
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
    if (sig->self && tt_py_name_is(key, "self")) {
        PyErr_Format(PyExc_TypeError, "%s() got multiple values for argument 'self'", sig->fn);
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
        tt_py_too_many(sig, nargs);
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
    bool made = strstr(expected, " | ") == NULL && PyUnicode_CompareWithASCIIString(got, "NoneType") != 0;
    size_t n = strcspn(expected, "[");
    for (size_t i = 0; made && i < sizeof makers / sizeof *makers; i++)
        if (strlen(makers[i]) == n && memcmp(makers[i], expected, n) == 0)
            return PyUnicode_FromFormat("; write %s(...) around it, or change the type in the Callable", makers[i]);
    return PyUnicode_FromString("; change what it returns, or the type in the Callable");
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

typedef struct {
    PyObject_HEAD
    Py_ssize_t borrows;
    PyObject *weak;
} tt_py_object;

static bool tt_py_comes(const void *borrows, int deep);

static bool tt_py_returns(unsigned long thread, int deep) {
    TT_EACH_MARK(m) {
        if (m->thread != thread || m->what == TT_HOLDS) continue;
        return m->what == TT_AWAY || tt_py_comes(m->at, deep + 1);
    }
    return false;
}

static bool tt_py_comes(const void *borrows, int deep) {
    bool held = false;
    TT_EACH_MARK(m) {
        if (m->what != TT_HOLDS || m->at != borrows) continue;
        if (m->thread == tt_me() || deep > TT_PY_LINKS || !tt_py_returns(m->thread, deep)) return false;
        held = true;
    }
    return held;
}

static bool tt_py_claimable(const Py_ssize_t *borrows, bool exclusive) {
    return exclusive ? *borrows == 0 : *borrows >= 0;
}

static bool tt_py_soon(const void *borrows, bool exclusive) {
    if (!tt_py_comes(borrows, 0)) {
        PyErr_SetString(PyExc_RuntimeError, exclusive ? "Already borrowed" : "Already mutably borrowed");
        return false;
    }
    tt_wait away = tt_wait_begin(borrows);
    nanosleep(&(struct timespec){0, 1000000}, NULL);
    tt_wait_end(away);
    return PyErr_CheckSignals() == 0;
}

static bool tt_py_claim(Py_ssize_t *borrows, bool exclusive) {
    while (!tt_py_claimable(borrows, exclusive))
        if (!tt_py_soon(borrows, exclusive)) return false;
    *borrows = exclusive ? -1 : *borrows + 1;
    return true;
}

static void tt_py_unclaim(Py_ssize_t *borrows) { *borrows = *borrows < 0 ? 0 : *borrows - 1; }

static bool tt_py_borrow(tt_py_object *o, bool exclusive) {
    bool ok = tt_py_claim(&o->borrows, exclusive);
    if (ok) tt_mark_add(TT_HOLDS, &o->borrows);
    return ok;
}

static void tt_py_rested(tt_py_object *o) { tt_mark_end(TT_HOLDS, &o->borrows); }

static void tt_py_release(tt_py_object *o) {
    tt_py_rested(o);
    tt_py_unclaim(&o->borrows);
}

typedef struct {
    Py_ssize_t *borrows;
    bool exclusive;
} tt_py_use;

static void tt_py_rest(const tt_py_use *uses, int n) {
    while (n-- > 0) tt_mark_end(TT_HOLDS, uses[n].borrows);
}

static void tt_py_give(const tt_py_use *uses, int n) {
    tt_py_rest(uses, n);
    while (n-- > 0) tt_py_unclaim(uses[n].borrows);
}

static bool tt_py_take(const tt_py_use *uses, int n) {
    for (int k = 0; k < n; k++) {
        if (tt_py_claimable(uses[k].borrows, uses[k].exclusive)) continue;
        if (!tt_py_soon(uses[k].borrows, uses[k].exclusive)) return false;
        k = -1;
    }
    for (int k = 0; k < n; k++) {
        tt_py_claim(uses[k].borrows, uses[k].exclusive);
        tt_mark_add(TT_HOLDS, uses[k].borrows);
    }
    return true;
}

static void tt_py_memory(void *o) {
    if (PyObject_IS_GC((PyObject *)o)) PyObject_GC_Del(o);
    else PyObject_Free(o);
}

static bool tt_py_ours(PyObject *o) { return Py_TYPE(o)->tp_free == tt_py_memory; }

static bool tt_py_ready(PyObject *const *given, const char *needs, const tt_py_use *uses, int n) {
    for (;;) {
        const Py_ssize_t *busy = NULL;
        bool exclusive = false;
        for (int k = 0; !busy && needs[k]; k++) {
            if (needs[k] == '-' || !given[k] || !tt_py_ours(given[k])) continue;
            const Py_ssize_t *borrows = &((tt_py_object *)given[k])->borrows;
            exclusive = needs[k] == 'x';
            if (!tt_py_claimable(borrows, exclusive)) busy = borrows;
        }
        for (int k = 0; !busy && k < n; k++) {
            exclusive = uses[k].exclusive;
            if (!tt_py_claimable(uses[k].borrows, exclusive)) busy = uses[k].borrows;
        }
        if (!busy || !tt_py_comes(busy, 0)) return true;
        if (!tt_py_soon(busy, exclusive)) return false;
    }
}

static tt_py_object *tt_py_lend(const tt_py_at *at, PyObject *o, PyTypeObject *type, const char *name, bool exclusive) {
    if (!Py_IS_TYPE(o, type)) {
        tt_py_wrong(at, name, o);
        return NULL;
    }
    return tt_py_apart(at, o) && tt_py_borrow((tt_py_object *)o, exclusive) ? (tt_py_object *)o : NULL;
}

static bool tt_py_watch(PyObject *held, PyObject *o, bool deep) {
    bool ours = tt_py_ours(o), holds = PyList_Check(o) || PyTuple_Check(o) || PyDict_Check(o);
    if (!ours && !holds && !PyAnySet_Check(o) && !PyByteArray_Check(o)) return true;
    if (ours && !tt_py_borrow((tt_py_object *)o, false)) return false;
    PyObject *items = ours ? Py_NewRef(Py_None) : tt_py_items_of(o), *pair = items ? PyTuple_Pack(2, o, items) : NULL;
    bool ok = pair && PyList_Append(held, pair) == 0;
    Py_XDECREF(pair);
    if (ours && !ok) tt_py_release((tt_py_object *)o);
    if (ok && deep && holds) {
        ok = Py_EnterRecursiveCall(" while reading an argument") == 0;
        for (Py_ssize_t i = 0; ok && i < PyTuple_GET_SIZE(items); i++)
            ok = tt_py_watch(held, PyTuple_GET_ITEM(items, i), true);
        Py_LeaveRecursiveCall();
    }
    Py_XDECREF(items);
    return ok;
}

static void tt_py_loosen(PyObject *held, void (*loosen)(tt_py_object *o)) {
    tt_py_walk w = held ? tt_py_walk_of(held) : (tt_py_walk){.failed = true};
    while (tt_py_next_item(&w)) {
        PyObject *o = PyTuple_GET_ITEM(w.item, 0);
        if (tt_py_ours(o)) loosen((tt_py_object *)o);
    }
}

static void tt_py_unwatch(PyObject *held) {
    tt_py_loosen(held, tt_py_release);
    Py_XDECREF(held);
}

static PyObject *tt_py_watched(PyObject *const *given, size_t n, bool deep) {
    PyObject *held = PyList_New(0);
    bool ok = held != NULL;
    for (size_t k = 0; ok && k < n; k++) ok = !given[k] || tt_py_watch(held, given[k], deep);
    if (ok) return held;
    tt_py_unwatch(held);
    return NULL;
}

static bool tt_py_unmoved(PyObject *held) {
    bool same = true;
    tt_py_walk w = tt_py_walk_of(held);
    while (same && tt_py_next_item(&w)) {
        PyObject *o = PyTuple_GET_ITEM(w.item, 0), *now = tt_py_ours(o) ? NULL : tt_py_items_of(o);
        same = tt_py_ours(o) || (now && tt_py_same_items(now, PyTuple_GET_ITEM(w.item, 1)));
        Py_XDECREF(now);
    }
    tt_py_walk_stop(&w);
    return same;
}

static bool tt_py_unread(const tt_py_at *at, PyObject *held) {
    bool same = tt_py_unmoved(held);
    if (!same && !PyErr_Occurred()) tt_py_moved(at, "reads a copy of it");
    return same;
}

static bool tt_py_left_alone(PyObject *callee, PyObject *held) {
    if (!held) return true;
    tt_py_held raised = tt_py_hold();
    bool same = tt_py_unmoved(held);
    tt_py_unwatch(held);
    PyObject *name = same || PyErr_Occurred() ? NULL : tt_py_name_of(callee);
    if (name)
        PyErr_Format(PyExc_RuntimeError, "%U changed what the module gave it, which is a copy; "
                     "return the changed value instead", name);
    Py_XDECREF(name);
    if (same) tt_py_unhold(raised);
    else tt_py_unwritten(raised);
    return same;
}

static tt_py_object *tt_py_alloc(PyTypeObject *type, size_t size) {
    bool collected = PyType_IS_GC(type);
    tt_py_object *o = collected ? PyObject_GC_New(tt_py_object, type) : (tt_py_object *)PyObject_Malloc(size);
    if (!o) return (tt_py_object *)PyErr_NoMemory();
    if (!collected) PyObject_Init((PyObject *)o, type);
    o->borrows = 0;
    o->weak = NULL;
    return o;
}

static PyObject *tt_py_made(tt_py_object *o) {
    if (PyObject_IS_GC((PyObject *)o)) PyObject_GC_Track(o);
    return (PyObject *)o;
}

#define TT_PY_SEEN_DEEP 1000

typedef struct tt_py_seer tt_py_seer;
struct tt_py_seer {
    int (*at)(tt_py_seer *s, void **place, bool needed);
    visitproc visit;
    void *arg;
    int depth;
};

static bool tt_py_deeper(tt_py_seer *s) { return s->depth < TT_PY_SEEN_DEEP && ++s->depth; }

static int tt_py_see_object(PyObject *o, tt_py_seer *s) { return o ? s->visit(o, s->arg) : 0; }

static int tt_py_see_place(tt_py_seer *s, void **place, bool needed) {
    (void)needed;
    return tt_py_see_object((PyObject *)*place, s);
}

static int tt_py_empty_place(tt_py_seer *s, void **place, bool needed) {
    (void)s;
    PyObject *held = (PyObject *)*place;
    if (!held) return 0;
    *place = needed ? Py_NewRef(Py_None) : NULL;
    tt_py_let_go(held);
    return 0;
}

static int tt_py_see_exception(tt_exception *e, tt_py_seer *s) {
    if (!tt_py_deeper(s)) return 0;
    if (s->at(s, &e->outside, false) || s->at(s, &e->given, false)) return 1;
    int64_t twice = e->cause == e->context;
    if (e->cause && e->cause->shares == twice && tt_py_see_exception(e->cause, s)) return 1;
    if (e->context && !twice && !e->context->shares && tt_py_see_exception(e->context, s)) return 1;
    for (tt_exception *part = e->parts; part < e->parts + e->parts_len; part++)
        if (tt_py_see_exception(part, s)) return 1;
    s->depth--;
    return 0;
}

static int tt_py_traversed(PyObject *self, visitproc visit, void *arg, int (*reach)(PyObject *, tt_py_seer *)) {
    Py_VISIT(Py_TYPE(self));
    tt_py_seer s = {tt_py_see_place, visit, arg, 0};
    return ((tt_py_object *)self)->borrows < 0 ? 0 : reach(self, &s);
}

static int tt_py_cleared(PyObject *self, int (*reach)(PyObject *, tt_py_seer *)) {
    tt_py_object *o = (tt_py_object *)self;
    if (o->borrows) return 0;
    tt_py_seer s = {tt_py_empty_place, NULL, NULL, 0};
    o->borrows = -1;
    reach(self, &s);
    o->borrows = 0;
    return 0;
}

static bool tt_py_resting(bool running) {
    if (running) PyErr_SetString(PyExc_ValueError, "generator already executing");
    return !running;
}

static bool tt_py_begins(PyObject *given) {
    if (given == Py_None) return true;
    PyErr_SetString(PyExc_TypeError, "can't send non-None value to a just-started generator");
    return false;
}

static PyObject *tt_py_ended(PyObject *made) {
    if (!made && !PyErr_Occurred()) PyErr_SetNone(PyExc_StopIteration);
    return made;
}

static PyObject *tt_py_error_of(PyObject *kind, PyObject *value) {
    if (PyExceptionInstance_Check(kind)) {
        if (value == Py_None) {
            PyErr_Restore(Py_NewRef((PyObject *)Py_TYPE(kind)), Py_NewRef(kind), PyException_GetTraceback(kind));
            return tt_py_fetched();
        }
        PyErr_SetString(PyExc_TypeError, "instance exception may not have a separate value");
        return NULL;
    }
    if (PyExceptionClass_Check(kind)) {
        PyErr_Restore(Py_NewRef(kind), Py_NewRef(value), NULL);
        return tt_py_fetched();
    }
    PyErr_Format(PyExc_TypeError, "exceptions must be classes or instances deriving from BaseException, not %s",
                 Py_TYPE(kind)->tp_name);
    return NULL;
}

static PyObject *tt_py_error_given(PyObject *const *given, Py_ssize_t n) {
    if (n < 1 || n > 3) {
        const char *bound = n < 1 ? "at least 1 argument" : "at most 3 arguments";
        PyErr_Format(PyExc_TypeError, "throw expected %s, got %zd", bound, n);
        return NULL;
    }
#if PY_VERSION_HEX >= 0x030C0000
    if (n > 1 && PyErr_WarnEx(PyExc_DeprecationWarning,
                              "the (type, exc, tb) signature of generator.throw() is deprecated, "
                              "use the single-arg signature instead.",
                              1) < 0) {
        return NULL;
    }
#endif
    PyObject *trace = n > 2 ? given[2] : Py_None;
    if (trace != Py_None && !PyTraceBack_Check(trace)) {
        PyErr_SetString(PyExc_TypeError, "throw() third argument must be a traceback object");
        return NULL;
    }
    PyObject *value = tt_py_error_of(given[0], n > 1 ? given[1] : Py_None);
    if (value && trace != Py_None) PyException_SetTraceback(value, trace);
    return value;
}

static void tt_py_throw_in(PyObject *value, bool begun) {
    tt_py_pass_value(value);
#if PY_VERSION_HEX < 0x030C0000
    if (!begun && tt_raised.error == TT_STOP_ITERATION) tt_iteration_raised("generator raised StopIteration");
#else
    (void)begun;
#endif
}

static PyObject *tt_py_returned(PyObject *last) {
    if (last && last != Py_None) {
        PyObject *stop = PyObject_CallOneArg(PyExc_StopIteration, last);
        if (stop) PyErr_SetObject(PyExc_StopIteration, stop);
        Py_XDECREF(stop);
    }
    Py_XDECREF(last);
    return NULL;
}

static void tt_py_free(PyObject *o) {
    PyTypeObject *type = Py_TYPE(o);
    tt_py_memory(o);
    Py_DECREF(type);
}

static void tt_py_unseen(PyObject *o) {
    if (PyObject_IS_GC(o)) PyObject_GC_UnTrack(o);
    if (!((tt_py_object *)o)->weak) return;
    tt_py_aside kept = tt_py_put_aside();
    PyObject_ClearWeakRefs(o);
    tt_py_take_back(kept);
}

static int tt_py_undeletable(PyObject *value) {
    if (value) return 1;
    PyErr_SetString(PyExc_TypeError, "can't delete attribute");
    return 0;
}

static PyObject *tt_py_render(PyObject *o, void (*show)(PyObject *)) {
    if (!tt_py_borrow((tt_py_object *)o, false)) return NULL;
    tt_text text = {0};
    tt_text *was = tt_capture(&text);
    show(o);
    tt_capture(was);
    tt_py_release((tt_py_object *)o);
    PyObject *s = tt_unwinding ? tt_py_raise() : PyUnicode_DecodeUTF8(text.ptr, (Py_ssize_t)text.len, NULL);
    tt_free(text.ptr);
    return s;
}

static PyObject *tt_py_shown(PyObject *o, const char *type, const char *const *names, PyObject *(*items)(PyObject *)) {
    int within = Py_ReprEnter(o);
    if (within) return within > 0 ? PyUnicode_FromString("...") : NULL;
    PyObject *held = items(o), *text = held ? PyUnicode_FromFormat("%s(", type) : NULL;
    for (Py_ssize_t k = 0; text && k < PyTuple_GET_SIZE(held); k++) {
        PyObject *item = PyTuple_GET_ITEM(held, k);
        PyUnicode_AppendAndDel(&text, PyUnicode_FromFormat("%s%s=%R", k ? ", " : "", names[k], item));
    }
    if (text) PyUnicode_AppendAndDel(&text, PyUnicode_FromString(")"));
    Py_XDECREF(held);
    Py_ReprLeave(o);
    return text;
}

typedef PyObject *(*tt_py_call)(PyObject *self, PyObject *const *args, Py_ssize_t nargs, PyObject *kw);

static PyObject *tt_py_unfit(void) {
    if (!PyErr_ExceptionMatches(PyExc_TypeError)) return NULL;
    PyErr_Clear();
    return Py_NewRef(Py_NotImplemented);
}

static PyObject *tt_py_binary(PyObject *a, PyObject *b, PyTypeObject *type, tt_py_call forward, tt_py_call back) {
    bool first = Py_IS_TYPE(a, type);
    PyObject *self = first ? a : b, *other = first ? b : a;
    tt_py_call call = first ? forward : back;
    return call ? call(self, &other, 1, NULL) : Py_NewRef(Py_NotImplemented);
}

static PyObject *tt_py_power(PyObject *const given[3], PyTypeObject *type, tt_py_call forward, tt_py_call back) {
    if (given[2] == Py_None) return tt_py_binary(given[0], given[1], type, forward, back);
    if (!forward || !Py_IS_TYPE(given[0], type)) return Py_NewRef(Py_NotImplemented);
    return forward(given[0], given + 1, 2, NULL);
}

static Py_ssize_t tt_py_length(PyObject *n) {
    Py_ssize_t size = n ? PyLong_AsSsize_t(n) : -1;
    Py_XDECREF(n);
    if (size < 0 && !PyErr_Occurred()) PyErr_SetString(PyExc_ValueError, "__len__() should return >= 0");
    return size < 0 ? -1 : size;
}

static int tt_py_truth(PyObject *answer) {
    int yes = answer ? answer == Py_True : -1;
    Py_XDECREF(answer);
    return yes;
}

static int tt_py_stored(PyObject *done) {
    Py_XDECREF(done);
    return done ? 0 : -1;
}

static PyObject *tt_py_lacking(const char *method) {
    PyErr_SetString(PyExc_AttributeError, method);
    return NULL;
}

static PyObject *tt_py_item(PyObject *self, Py_ssize_t i) {
    PyObject *index = PyLong_FromSsize_t(i), *item = index ? PyObject_GetItem(self, index) : NULL;
    Py_XDECREF(index);
    return item;
}

static PyObject *tt_py_unequal(PyObject *equal) {
    if (!equal || equal == Py_NotImplemented) return equal;
    PyObject *other = PyBool_FromLong(equal == Py_False);
    Py_DECREF(equal);
    return other;
}

static Py_hash_t tt_py_identity(PyObject *o) { return PyBaseObject_Type.tp_hash(o); }

static bool tt_py_leaving(const char *fn, PyObject *const *args, Py_ssize_t nargs, PyObject *kw, PyObject **given) {
    if (nargs != 3 || (kw && PyTuple_GET_SIZE(kw))) {
        PyErr_Format(PyExc_TypeError, "%s() takes self and the type, value and traceback of an exception", fn);
        return false;
    }
    given[1] = args[0] == Py_None ? Py_False : Py_True;
    return true;
}

static int tt_py_compared(PyObject *a, PyObject *b) {
    if (!Py_IS_TYPE(b, Py_TYPE(a))) return 0;
    if (!tt_py_borrow((tt_py_object *)a, false)) return -1;
    if (tt_py_borrow((tt_py_object *)b, false)) return 1;
    tt_py_release((tt_py_object *)a);
    return -1;
}

static PyObject *tt_py_equal(PyObject *a, PyObject *b, bool eq) {
    tt_py_release((tt_py_object *)a);
    tt_py_release((tt_py_object *)b);
    return tt_unwinding ? tt_py_raise() : PyBool_FromLong(eq);
}

static bool tt_py_only_interpreter(const char *module) {
    static int64_t home = -1;
    int64_t here = PyInterpreterState_GetID(PyInterpreterState_Get());
    if (home < 0) home = here;
    if (home != here) PyErr_Format(PyExc_ImportError, "module %s does not support loading in subinterpreters", module);
    return home == here;
}

static PyTypeObject *tt_py_add_type(PyObject *m, const PyType_Spec *spec, bool exported) {
    PyObject *full = PyUnicode_FromFormat("%s.%s", PyModule_GetName(m), spec->name);
    PyType_Spec named = *spec;
    named.name = full ? PyUnicode_AsUTF8(full) : NULL;
    PyTypeObject *type = named.name ? (PyTypeObject *)PyType_FromSpec(&named) : NULL;
    Py_XDECREF(full);
    if (!type) return NULL;
    type->tp_name = spec->name;
    type->tp_weaklistoffset = offsetof(tt_py_object, weak);
    PyObject *doc = PyObject_GetAttrString((PyObject *)type, "__doc__");
    bool ok = doc && (PyObject_IsTrue(doc) || PyObject_SetAttrString((PyObject *)type, "__doc__", Py_None) == 0);
    Py_XDECREF(doc);
    if (ok && (!exported || PyModule_AddObjectRef(m, spec->name, (PyObject *)type) == 0)) return type;
    Py_DECREF(type);
    return NULL;
}

static PyObject *tt_py_reduced(PyObject *self, bool restored, PyObject *held) {
    PyObject *type = (PyObject *)Py_TYPE(self);
    PyObject *made = !held ? NULL : restored ? PyObject_GetAttrString(type, "_typethon_restore") : Py_NewRef(type);
    if (made) return Py_BuildValue("(NN)", made, held);
    Py_XDECREF(held);
    return NULL;
}

static PyObject *tt_py_uncopied(PyObject *self) {
    PyErr_Format(PyExc_TypeError, "cannot pickle '%s' object", Py_TYPE(self)->tp_name);
    return NULL;
}

static const char *const tt_py_described[] = {"__dataclass_fields__", "__dataclass_params__", "__match_args__",
                                              "__annotations__",      "__doc__",              "__replace__"};

static bool tt_py_copy_description(PyObject *from, PyObject *type) {
    for (size_t k = 0; k < sizeof tt_py_described / sizeof *tt_py_described; k++) {
        PyObject *v = PyObject_GetAttrString(from, tt_py_described[k]);
        if (!v && !PyErr_ExceptionMatches(PyExc_AttributeError)) return false;
        PyErr_Clear();
        int bad = v && PyObject_SetAttrString(type, tt_py_described[k], v) < 0;
        Py_XDECREF(v);
        if (bad) return false;
    }
    return true;
}

static void tt_py_unregister(PyObject *modules, PyObject *name) {
    tt_py_held raised = tt_py_hold();
    if (PyDict_DelItem(modules, name) < 0) PyErr_Clear();
    tt_py_unhold(raised);
}

static bool tt_py_globals(PyObject *globals, PyObject *name) {
    return globals && name && PyDict_SetItemString(globals, "__builtins__", PyEval_GetBuiltins()) == 0 &&
           PyDict_SetItemString(globals, "__name__", name) == 0;
}

static PyObject *tt_py_record(PyObject *cls, PyObject *items) {
    PyObject *r = PyObject_CallObject(cls, items);
    Py_DECREF(items);
    return r;
}

static PyObject *tt_py_read(PyObject *cls, tt_str text) {
    PyObject *made = PyObject_CallFunction(cls, "s#", text.ptr, (Py_ssize_t)text.len);
    tt_drop_str(&text);
    return made;
}

static bool tt_py_records(PyObject *m, const char *source, const char *const *names, PyObject **out[],
                          const int *public, size_t n) {
    PyObject *globals = PyDict_New(), *name = PyModule_GetNameObject(m), *done = NULL;
    bool ok = tt_py_globals(globals, name) && (done = PyRun_String(source, Py_file_input, globals, globals));
    for (size_t k = 0; ok && k < n; k++) {
        PyObject *cls = PyDict_GetItemString(globals, names[k]);
        ok = cls && ((public && !public[k]) || PyModule_AddObjectRef(m, names[k], cls) == 0);
        if (ok && out) *out[k] = Py_NewRef(cls);
    }
    Py_XDECREF(done);
    Py_XDECREF(name);
    Py_XDECREF(globals);
    return ok;
}

static bool tt_py_class_constants(PyObject *type, const char *source) {
    PyObject *values = PyDict_New(), *globals = PyDict_New();
    bool ok = values && globals && PyDict_SetItemString(globals, "__builtins__", PyEval_GetBuiltins()) == 0;
    PyObject *done = ok ? PyRun_String(source, Py_file_input, globals, values) : NULL;
    tt_py_walk w = done ? tt_py_walk_of(values) : (tt_py_walk){.failed = true};
    ok = done != NULL;
    while (ok && tt_py_next_pair(&w)) ok = PyObject_SetAttr(type, w.key, w.item) == 0;
    tt_py_walk_stop(&w);
    Py_XDECREF(done);
    Py_XDECREF(globals);
    Py_XDECREF(values);
    return ok;
}

static bool tt_py_describe(PyObject *m, const char *source, PyTypeObject *const *types, size_t n) {
    PyObject *globals = PyDict_New(), *locals = PyDict_New(), *name = PyModule_GetNameObject(m), *done = NULL;
    bool ok = locals && tt_py_globals(globals, name);
    for (size_t k = 0; ok && k < n; k++)
        ok = PyDict_SetItemString(globals, types[k]->tp_name, (PyObject *)types[k]) == 0;
    PyObject *modules = PyImport_GetModuleDict();
    int present = ok ? PyDict_Contains(modules, name) : -1;
    ok = present == 1 || (present == 0 && PyDict_SetItem(modules, name, m) == 0);
    ok = ok && (done = PyRun_String(source, Py_file_input, globals, locals));
    if (present == 0) tt_py_unregister(modules, name);
    for (size_t k = 0; ok && k < n; k++) {
        PyObject *from = PyDict_GetItemString(locals, types[k]->tp_name);
        ok = from && tt_py_copy_description(from, (PyObject *)types[k]);
    }
    Py_XDECREF(done);
    Py_XDECREF(name);
    Py_XDECREF(locals);
    Py_XDECREF(globals);
    return ok;
}
