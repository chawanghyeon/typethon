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
    Py_ssize_t k = PyList_GET_SIZE(list);
    if (k == 0) {
        Py_DECREF(list);
        return 1;
    }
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
        PyErr_Format(PyExc_TypeError, "%s() missing %zd required %s argument%s: %U", sig->fn, k,
                     kind == 'K' ? "keyword-only" : "positional", k == 1 ? "" : "s", text);
    Py_XDECREF(text);
    Py_DECREF(list);
    return 0;
}

static int tt_py_keyword(const tt_py_sig *sig, Py_ssize_t nargs, PyObject *key, PyObject *value, PyObject **given) {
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
    Py_ssize_t pos = 0;
    if (!tt_py_positional(sig, PySequence_Fast_ITEMS(args), PyTuple_GET_SIZE(args), given)) return 0;
    PyObject *key, *value;
    int ok = 1;
    while (ok && kw && PyDict_Next(kw, &pos, &key, &value))
        ok = tt_py_keyword(sig, PyTuple_GET_SIZE(args), key, value, given);
    return tt_py_done(sig, ok, PyTuple_GET_SIZE(args), given);
}

static int tt_py_apart(const tt_py_sig *sig, PyObject **given, Py_ssize_t changed, Py_ssize_t other) {
    PyObject *o = given[changed], *second = given[other], *key, *value;
    char kind = other < sig->self ? 'P' : sig->kinds[other - sig->self];
    bool same = o == second;
    if (kind == '*')
        for (Py_ssize_t i = 0; i < PyTuple_GET_SIZE(second); i++) same = same || PyTuple_GET_ITEM(second, i) == o;
    for (Py_ssize_t at = 0; kind == '&' && PyDict_Next(second, &at, &key, &value);) same = same || value == o;
    if (!same) return 1;
    const char *name = changed < sig->self ? "self" : sig->names[changed - sig->self];
    PyErr_Format(PyExc_TypeError,
                 "%s() got the same %.200s as '%s' and '%s', and it changes '%s'; pass a copy for one of them", sig->fn,
                 Py_TYPE(o)->tp_name, name, other < sig->self ? "self" : sig->names[other - sig->self], name);
    return 0;
}

typedef struct tt_py_at {
    const struct tt_py_at *up;
    const char *fn, *name, *step;
    Py_ssize_t item;
    PyObject *key;
    bool or_none;
} tt_py_at;

static PyObject *tt_py_result_of(PyObject *called) {
    PyObject *name = PyObject_GetAttrString(called, "__qualname__");
    if (!name) PyErr_Clear();
    PyObject *where = PyUnicode_FromFormat(name ? "result of %S()" : "result of %R", name ? name : called);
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

static int tt_py_unlike(const tt_py_at *at, const char *expected, PyObject *o, const char *why) {
    return tt_py_fail(at, expected, PyUnicode_FromFormat("%.200s %s", Py_TYPE(o)->tp_name, why));
}

static int tt_py_unordered(const tt_py_at *at, const char *expected, PyObject *o) {
    return PyODict_Check(o) ? tt_py_wrong(at, expected, o) : 1;
}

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
    if (!PyUnicode_Check(o)) return tt_py_wrong(at, "str", o);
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
    if (!PyUnicode_Check(o)) return tt_py_wrong(at, expected, o);
    Py_ssize_t size;
    const char *p = PyUnicode_AsUTF8AndSize(o, &size);
    if (!p) return 0;
    for (int i = 0; i < n; i++)
        if (size == sizes[i] && memcmp(p, values[i], (size_t)size) == 0) return tt_py_str(at, o, out);
    return tt_py_other(at, expected, o);
}

static int tt_py_text_of(const tt_py_at *at, PyObject *o, tt_str *out) {
    PyObject *s = PyObject_Str(o);
    int ok = s && tt_py_str(at, s, out);
    Py_XDECREF(s);
    return ok;
}

static PyObject *tt_py_made_of_text(PyObject *type, const tt_str *v) {
    PyObject *s = PyUnicode_DecodeUTF8(v->ptr, v->len, NULL);
    PyObject *made = s ? PyObject_CallOneArg(type, s) : NULL;
    Py_XDECREF(s);
    return made;
}

static int tt_py_bytes(const tt_py_at *at, PyObject *o, tt_bytes *out) {
    if (!PyBytes_Check(o)) return tt_py_wrong(at, "bytes", o);
    *out = tt_bytes_new(PyBytes_AS_STRING(o), PyBytes_GET_SIZE(o));
    return 1;
}

static bool tt_py_refill_list(PyObject *o, PyObject *made, PyObject **old) {
    *old = made ? PyList_GetSlice(o, 0, PyList_GET_SIZE(o)) : NULL;
    bool ok = *old && PyList_SetSlice(o, 0, PyList_GET_SIZE(o), made) == 0;
    Py_XDECREF(made);
    return ok;
}

static bool tt_py_refill_dict(PyObject *o, PyObject *made, PyObject **old) {
    *old = made ? PyDict_Items(o) : NULL;
    if (*old) PyDict_Clear(o);
    bool ok = *old && PyDict_Update(o, made) == 0;
    Py_XDECREF(made);
    return ok;
}

static bool tt_py_refill_set(PyObject *o, PyObject *made, PyObject **old) {
    if (!made) return false;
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
    *old = made;
    return true;
}

typedef struct {
    PyObject_HEAD
    Py_ssize_t borrows;
} tt_py_object;

static bool tt_py_claim(Py_ssize_t *borrows, bool exclusive) {
    if (exclusive ? *borrows != 0 : *borrows < 0) {
        PyErr_SetString(PyExc_RuntimeError, exclusive ? "Already borrowed" : "Already mutably borrowed");
        return false;
    }
    *borrows = exclusive ? -1 : *borrows + 1;
    return true;
}

static void tt_py_unclaim(Py_ssize_t *borrows) { *borrows = *borrows < 0 ? 0 : *borrows - 1; }

static bool tt_py_borrow(tt_py_object *o, bool exclusive) { return tt_py_claim(&o->borrows, exclusive); }

static void tt_py_release(tt_py_object *o) { tt_py_unclaim(&o->borrows); }

typedef struct {
    Py_ssize_t *borrows;
    bool exclusive;
} tt_py_use;

static void tt_py_give(const tt_py_use *uses, int n) {
    while (n-- > 0) tt_py_unclaim(uses[n].borrows);
}

static bool tt_py_take(const tt_py_use *uses, int n) {
    for (int k = 0; k < n; k++) {
        if (tt_py_claim(uses[k].borrows, uses[k].exclusive)) continue;
        tt_py_give(uses, k);
        return false;
    }
    return true;
}

static tt_py_object *tt_py_lend(const tt_py_at *at, PyObject *o, PyTypeObject *type, const char *name, bool exclusive) {
    if (!Py_IS_TYPE(o, type)) {
        tt_py_wrong(at, name, o);
        return NULL;
    }
    return tt_py_borrow((tt_py_object *)o, exclusive) ? (tt_py_object *)o : NULL;
}

static tt_py_object *tt_py_alloc(PyTypeObject *type, size_t size) {
    tt_py_object *o = (tt_py_object *)PyObject_Malloc(size);
    if (!o) return (tt_py_object *)PyErr_NoMemory();
    PyObject_Init((PyObject *)o, type);
    o->borrows = 0;
    return o;
}

static bool tt_py_resting(bool running) {
    if (running) PyErr_SetString(PyExc_ValueError, "generator already executing");
    return !running;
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
    PyObject_Free(o);
    Py_DECREF(type);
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

static PyTypeObject *tt_py_add_type(PyObject *m, PyType_Spec *spec, bool exported) {
    PyObject *type = PyType_FromSpec(spec), *name = PyModule_GetNameObject(m);
    int bad = !type || !name || PyObject_SetAttrString(type, "__module__", name) < 0 ||
              (exported && PyModule_AddObjectRef(m, spec->name, type) < 0);
    Py_XDECREF(name);
    if (!bad) return (PyTypeObject *)type;
    Py_XDECREF(type);
    return NULL;
}

static PyObject *tt_py_field_values(PyObject *self) {
    PyGetSetDef *fields = Py_TYPE(self)->tp_getset;
    Py_ssize_t n = 0;
    while (fields[n].set) n++;
    PyObject *args = PyTuple_New(n);
    for (Py_ssize_t k = 0; args && k < n; k++) {
        PyObject *v = fields[k].get(self, fields[k].closure);
        if (!v) Py_CLEAR(args);
        else PyTuple_SET_ITEM(args, k, v);
    }
    return args;
}

static PyObject *tt_py_reduce(PyObject *self, PyObject *unused) {
    PyObject *args = tt_py_field_values(self);
    return args ? Py_BuildValue("(ON)", (PyObject *)Py_TYPE(self), args) : NULL;
}

static PyObject *tt_py_reduce_restored(PyObject *self, PyObject *unused) {
    PyObject *restore = PyObject_GetAttrString((PyObject *)Py_TYPE(self), "_typethon_restore");
    PyObject *args = restore ? tt_py_field_values(self) : NULL;
    if (!args) {
        Py_XDECREF(restore);
        return NULL;
    }
    return Py_BuildValue("(NN)", restore, args);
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

static PyObject *tt_py_twin(const char *module, const char *name) {
    PyObject *from = PyImport_ImportModule(module), *cls = from ? PyObject_GetAttrString(from, name) : NULL;
    Py_XDECREF(from);
    return cls;
}

static PyObject *tt_py_read(PyObject *cls, tt_str text) {
    PyObject *made = PyObject_CallFunction(cls, "s#", text.ptr, (Py_ssize_t)text.len);
    tt_drop_str(&text);
    return made;
}

static PyObject *tt_py_twin_made(PyObject *cls, PyObject **parts, Py_ssize_t n) {
    PyObject *items = PyTuple_New(n);
    bool ok = items != NULL;
    for (Py_ssize_t k = 0; k < n; k++) {
        ok = ok && parts[k];
        if (items && parts[k]) PyTuple_SET_ITEM(items, k, parts[k]);
        else Py_XDECREF(parts[k]);
    }
    if (ok) return tt_py_record(cls, items);
    Py_XDECREF(items);
    return NULL;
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
