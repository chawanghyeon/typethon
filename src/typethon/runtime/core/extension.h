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

static int tt_py_bytes(const tt_py_at *at, PyObject *o, tt_bytes *out) {
    if (!PyBytes_Check(o)) return tt_py_wrong(at, "bytes", o);
    *out = tt_bytes_new(PyBytes_AS_STRING(o), PyBytes_GET_SIZE(o));
    return 1;
}

#define PyExc_CancelledError PyExc_BaseException
#define PyExc_DecimalException PyExc_ArithmeticError
#define PyExc_InvalidOperation PyExc_ArithmeticError
#define PyExc_DivisionByZero PyExc_ZeroDivisionError
#define PyExc_Overflow PyExc_ArithmeticError
#define PyExc_ZoneInfoNotFoundError PyExc_KeyError

static PyObject **const tt_py_errors[] = {
    [TT_ARITHMETIC_ERROR] = &PyExc_ArithmeticError,
    [TT_ASSERTION_ERROR] = &PyExc_AssertionError,
    [TT_ATTRIBUTE_ERROR] = &PyExc_AttributeError,
    [TT_BROKEN_PIPE_ERROR] = &PyExc_BrokenPipeError,
    [TT_CONNECTION_ABORTED_ERROR] = &PyExc_ConnectionAbortedError,
    [TT_CONNECTION_ERROR] = &PyExc_ConnectionError,
    [TT_CONNECTION_REFUSED_ERROR] = &PyExc_ConnectionRefusedError,
    [TT_CONNECTION_RESET_ERROR] = &PyExc_ConnectionResetError,
    [TT_E_O_F_ERROR] = &PyExc_EOFError,
    [TT_CANCELLED_ERROR] = &PyExc_CancelledError,
    [TT_EXCEPTION] = &PyExc_Exception,
    [TT_FILE_EXISTS_ERROR] = &PyExc_FileExistsError,
    [TT_FILE_NOT_FOUND_ERROR] = &PyExc_FileNotFoundError,
    [TT_GENERATOR_EXIT] = &PyExc_GeneratorExit,
    [TT_INDEX_ERROR] = &PyExc_IndexError,
    [TT_IS_A_DIRECTORY_ERROR] = &PyExc_IsADirectoryError,
    [TT_KEY_ERROR] = &PyExc_KeyError,
    [TT_LOOKUP_ERROR] = &PyExc_LookupError,
    [TT_MEMORY_ERROR] = &PyExc_MemoryError,
    [TT_NOT_A_DIRECTORY_ERROR] = &PyExc_NotADirectoryError,
    [TT_NOT_IMPLEMENTED_ERROR] = &PyExc_NotImplementedError,
    [TT_O_S_ERROR] = &PyExc_OSError,
    [TT_OVERFLOW_ERROR] = &PyExc_OverflowError,
    [TT_PERMISSION_ERROR] = &PyExc_PermissionError,
    [TT_PROCESS_LOOKUP_ERROR] = &PyExc_ProcessLookupError,
    [TT_RECURSION_ERROR] = &PyExc_RecursionError,
    [TT_RUNTIME_ERROR] = &PyExc_RuntimeError,
    [TT_STOP_ASYNC_ITERATION] = &PyExc_StopAsyncIteration,
    [TT_STOP_ITERATION] = &PyExc_StopIteration,
    [TT_SYSTEM_EXIT] = &PyExc_SystemExit,
    [TT_TIMEOUT_ERROR] = &PyExc_TimeoutError,
    [TT_TYPE_ERROR] = &PyExc_TypeError,
    [TT_UNICODE_ERROR] = &PyExc_UnicodeError,
    [TT_UNICODE_DECODE_ERROR] = &PyExc_UnicodeDecodeError,
    [TT_UNICODE_ENCODE_ERROR] = &PyExc_UnicodeEncodeError,
    [TT_VALUE_ERROR] = &PyExc_ValueError,
    [TT_ZERO_DIVISION_ERROR] = &PyExc_ZeroDivisionError,
    [TT_DECIMAL_EXCEPTION] = &PyExc_DecimalException,
    [TT_INVALID_OPERATION] = &PyExc_InvalidOperation,
    [TT_DIVISION_BY_ZERO] = &PyExc_DivisionByZero,
    [TT_OVERFLOW] = &PyExc_Overflow,
    [TT_ZONE_INFO_NOT_FOUND_ERROR] = &PyExc_ZoneInfoNotFoundError,
};

static PyObject *tt_py_from_utf8(tt_str s) { return PyUnicode_DecodeUTF8(s.ptr, s.len, "replace"); }

static PyObject *tt_py_literal(tt_str written) {
    PyObject *ast = PyImport_ImportModule("ast"), *text = tt_py_from_utf8(written), *r = NULL;
    if (ast && text) r = PyObject_CallMethod(ast, "literal_eval", "O", text);
    Py_XDECREF(ast);
    Py_XDECREF(text);
    return r;
}

static PyObject *tt_py_raised(const tt_exception *e) {
    if (e->key == TT_INT_KEY) return PyLong_FromLongLong(e->key_int);
    if (e->key == TT_BOOL_KEY) return PyBool_FromLong((long)e->key_int);
    if (e->key == TT_TUPLE_KEY) return tt_py_literal(e->text);
    return tt_py_from_utf8(e->key == TT_STR_KEY ? e->key_str : e->text);
}

typedef PyObject *(*tt_py_thrown)(PyObject *type, tt_exception *e);
typedef bool (*tt_py_reader)(PyObject *value);

static PyObject **tt_py_user_errors;
static const tt_py_thrown *tt_py_user_thrown;
static const tt_py_reader *tt_py_user_readers;

typedef struct {
    PyObject *type, *value, *trace;
} tt_py_held;

static tt_py_held tt_py_hold(void) {
    tt_py_held held = {0};
#if PY_VERSION_HEX >= 0x030C0000
    held.value = PyErr_GetRaisedException();
#else
    PyErr_Fetch(&held.type, &held.value, &held.trace);
#endif
    return held;
}

static void tt_py_unhold(tt_py_held held) {
#if PY_VERSION_HEX >= 0x030C0000
    PyErr_SetRaisedException(held.value);
#else
    PyErr_Restore(held.type, held.value, held.trace);
#endif
}

static PyObject *tt_py_fetched(void) {
    tt_py_held held = tt_py_hold();
#if PY_VERSION_HEX < 0x030C0000
    PyErr_NormalizeException(&held.type, &held.value, &held.trace);
    if (held.trace) PyException_SetTraceback(held.value, held.trace);
    Py_XDECREF(held.type);
    Py_XDECREF(held.trace);
#endif
    return held.value;
}

static void tt_py_again(PyObject *value) {
    tt_py_held held = {0};
    held.value = Py_NewRef(value);
#if PY_VERSION_HEX < 0x030C0000
    held.type = Py_NewRef((PyObject *)Py_TYPE(value));
    held.trace = PyException_GetTraceback(value);
#endif
    tt_py_unhold(held);
}

static void tt_py_let_go(PyObject *o) {
    tt_suspended was = {tt_unwinding, tt_raised};
    tt_raised = (tt_exception){0};
    tt_unwinding = false;
    tt_text *into = tt_capture(NULL);
    tt_py_held held = tt_py_hold();
    Py_DECREF(o);
    tt_py_unhold(held);
    tt_capture(into);
    tt_close_end(was);
}

static tt_error tt_py_code_of(PyObject *type) {
    for (int k = 0; tt_py_user_errors[k]; k++)
        if (type == tt_py_user_errors[k]) return (tt_error)(TT_USER + k);
    for (int k = 0; k < TT_DECIMAL_EXCEPTION; k++)
        if (type == *tt_py_errors[k]) return (tt_error)k;
    return TT_PYTHON_ERROR;
}

static tt_error tt_py_code(PyObject *value) {
    PyObject *mro = Py_TYPE(value)->tp_mro;
    for (Py_ssize_t i = 0; i < PyTuple_GET_SIZE(mro); i++) {
        PyObject *type = PyTuple_GET_ITEM(mro, i);
        if (type == PyExc_BaseException || type == PyExc_GeneratorExit) break;
        tt_error code = tt_py_code_of(type);
        if (code != TT_PYTHON_ERROR) return code;
    }
    return TT_PYTHON_ERROR;
}

static void tt_py_tell_str(tt_str *into, PyObject *o) {
    Py_ssize_t size;
    const char *text = PyUnicode_AsUTF8AndSize(o, &size);
    if (text) tt_keep(into, tt_str_view(text, size), 0);
}

static void tt_py_tell_one(PyObject *only) {
    if (PyBool_Check(only) || PyLong_CheckExact(only)) {
        int64_t v = PyLong_AsLongLong(only);
        if (PyErr_Occurred()) return;
        tt_raised.key = PyBool_Check(only) ? TT_BOOL_KEY : TT_INT_KEY;
        tt_raised.key_int = v;
    } else if (tt_raised.error == TT_KEY_ERROR && PyUnicode_Check(only)) {
        tt_raised.key = TT_STR_KEY;
        tt_py_tell_str(&tt_raised.key_str, only);
    }
}

static void tt_py_tell_os(PyOSErrorObject *e) {
    int64_t code = PyLong_AsLongLong(e->myerrno);
    if (PyErr_Occurred()) return;
    tt_raised.key = TT_ERRNO_KEY;
    tt_raised.key_int = code;
    if (!e->filename || !PyUnicode_Check(e->filename)) return;
    tt_raised.key = TT_PATH_KEY;
    tt_py_tell_str(&tt_raised.key_str, e->filename);
}

static void tt_py_told(PyObject *value, tt_error code) {
    PyObject *said = code == TT_PYTHON_ERROR ? NULL : PyObject_Str(value);
    Py_ssize_t n = 0;
    const char *p = said ? PyUnicode_AsUTF8AndSize(said, &n) : NULL;
    tt_raise_str(code, tt_str_view(p ? p : "", n), 0);
    PyErr_Clear();
    Py_XDECREF(said);
    if (code == TT_PYTHON_ERROR) return;
    PyObject *args = ((PyBaseExceptionObject *)value)->args;
    Py_ssize_t count = PyTuple_GET_SIZE(args);
    bool numbered = PyObject_TypeCheck(value, (PyTypeObject *)PyExc_OSError) && ((PyOSErrorObject *)value)->myerrno;
    if (numbered) tt_py_tell_os((PyOSErrorObject *)value);
    else if (count == 1) tt_py_tell_one(PyTuple_GET_ITEM(args, 0));
    else if (!count) tt_raised.key = TT_NO_ARGS;
    else if (Py_TYPE(value)->tp_str == ((PyTypeObject *)PyExc_BaseException)->tp_str) tt_raised.key = TT_TUPLE_KEY;
    PyErr_Clear();
}

static void tt_py_pass_as(PyObject *value, tt_error code) {
    tt_py_reader read = code >= TT_USER && tt_py_user_readers ? tt_py_user_readers[code - TT_USER] : NULL;
    if (read && !read(value)) {
        PyErr_Clear();
        code = TT_PYTHON_ERROR;
        read = NULL;
    }
    if (!read) tt_py_told(value, code);
    tt_raised.outside = value;
}

static void tt_py_pass(void) {
    tt_text *into = tt_capture(NULL);
    PyObject *value = tt_py_fetched();
    tt_py_pass_as(value, tt_py_code(value));
    tt_capture(into);
}

static PyObject *tt_py_called(PyObject *callee, PyObject **given, size_t n, bool ok) {
    tt_text *into = tt_capture(NULL);
    PyObject *r = ok ? PyObject_Vectorcall(callee, given, n, NULL) : NULL;
    for (size_t k = 0; k < n; k++) Py_XDECREF(given[k]);
    tt_capture(into);
    return r;
}

static PyObject *tt_py_function(void *origin) {
    if (origin) return Py_NewRef((PyObject *)origin);
    PyErr_SetString(PyExc_TypeError, "Python cannot be given a function of the module yet; call it inside the module");
    return NULL;
}

static bool tt_py_same_callable(void *a, void *b) {
    bool methods = PyMethod_Check((PyObject *)a) && PyMethod_Check((PyObject *)b);
    if (!methods && !(PyCFunction_Check((PyObject *)a) && PyCFunction_Check((PyObject *)b))) return a == b;
    PyObject *same = PyObject_RichCompare((PyObject *)a, (PyObject *)b, Py_EQ);
    if (!same) PyErr_Clear();
    Py_XDECREF(same);
    return same == Py_True;
}

static size_t tt_py_write(const char *p, size_t n) {
    if (tt_unwinding) return n;
    Py_ssize_t used = 0;
    PyObject *text = PyUnicode_DecodeUTF8Stateful(p, (Py_ssize_t)n, NULL, &used);
    PyObject *out = text ? Py_XNewRef(PySys_GetObject("stdout")) : NULL;
    bool skip = text && (!out || out == Py_None || PyUnicode_GET_LENGTH(text) == 0);
    PyObject *r = skip ? Py_NewRef(Py_None) : text && out ? PyObject_CallMethod(out, "write", "O", text) : NULL;
    Py_XDECREF(out);
    Py_XDECREF(text);
    if (!r) {
        tt_py_pass_as(tt_py_fetched(), TT_PYTHON_ERROR);
        return n;
    }
    Py_DECREF(r);
    return (size_t)used;
}

static PyObject *tt_py_args(tt_str text, tt_str form) {
    bool several = form.len == 1 && form.ptr[0] == '*';
    PyObject *args = form.len ? tt_py_literal(several ? text : form) : NULL;
    if (args && PyTuple_Check(args)) return args;
    Py_XDECREF(args);
    PyErr_Clear();
    PyObject *said = tt_py_from_utf8(text);
    args = said ? PyTuple_Pack(1, said) : NULL;
    Py_XDECREF(said);
    return args;
}

static bool tt_py_start(PyObject *self, PyObject *args) {
    PyTypeObject *base = Py_TYPE(self);
    while (base->tp_flags & Py_TPFLAGS_HEAPTYPE) base = base->tp_base;
    return base->tp_init(self, args, NULL) == 0;
}

static bool tt_py_restart(PyObject *self, tt_str text, tt_str form) {
    PyObject *given = tt_py_args(text, form);
    bool ok = given && tt_py_start(self, given);
    Py_XDECREF(given);
    return ok;
}

static PyObject *tt_py_instance(PyObject *type, tt_str text, tt_str form) {
    PyObject *args = tt_py_args(text, form);
    PyObject *o = args ? ((PyTypeObject *)type)->tp_new((PyTypeObject *)type, args, NULL) : NULL;
    if (o && !tt_py_start(o, args)) Py_CLEAR(o);
    Py_XDECREF(args);
    return o;
}

static bool tt_py_set(PyObject *o, const char *name, PyObject *value) {
    bool ok = value && PyObject_SetAttrString(o, name, value) == 0;
    Py_XDECREF(value);
    return ok;
}

static PyObject *tt_py_method(PyTypeObject *type, PyMethodDef *def) {
    if (!(def->ml_flags & METH_STATIC)) return PyDescr_NewMethod(type, def);
    PyObject *f = PyCFunction_New(def, NULL), *made = f ? PyStaticMethod_New(f) : NULL;
    Py_XDECREF(f);
    return made;
}

static bool tt_py_extend(PyObject *type, PyMethodDef *methods, PyGetSetDef *fields) {
    bool ok = true;
    for (; ok && methods->ml_name; methods++)
        ok = tt_py_set(type, methods->ml_name, tt_py_method((PyTypeObject *)type, methods));
    for (; ok && fields->name; fields++)
        ok = tt_py_set(type, fields->name, PyDescr_NewGetSet((PyTypeObject *)type, fields));
    return ok;
}

static PyObject *tt_py_add_exception(PyObject *m, const char *qualified, PyObject *base, bool exported) {
    PyObject *type = PyErr_NewException(qualified, base, NULL);
    if (type && exported && PyModule_AddObjectRef(m, strrchr(qualified, '.') + 1, type) < 0) Py_CLEAR(type);
    return type;
}

static PyObject *tt_py_raise(void) {
    tt_unwinding = false;
    tt_exception e = tt_take();
    if (e.outside && (e.error < TT_USER || !e.data)) {
        tt_py_again((PyObject *)e.outside);
        tt_drop_exception(&e);
        return NULL;
    }
    PyObject *type = e.error >= TT_USER ? tt_py_user_errors[e.error - TT_USER] : *tt_py_errors[e.error];
    if (e.error == TT_UNICODE_DECODE_ERROR || e.error == TT_UNICODE_ENCODE_ERROR) type = PyExc_UnicodeError;
    tt_py_thrown made = e.error >= TT_USER && e.data ? tt_py_user_thrown[e.error - TT_USER] : NULL;
    if (made) {
        PyObject *raised = made(type, &e);
        if (raised && e.outside) tt_py_again(raised);
        else if (raised) PyErr_SetObject(type, raised);
        tt_drop_exception(&e);
        Py_XDECREF(raised);
        return NULL;
    }
    tt_settle_text(&e);
    if (e.key == TT_NO_ARGS) {
        PyErr_SetNone(type);
        tt_drop_exception(&e);
        return NULL;
    }
    PyObject *value = tt_py_raised(&e), *args = value ? PyTuple_Pack(1, value) : NULL;
    tt_drop_exception(&e);
    if (args) PyErr_SetObject(type, args);
    Py_XDECREF(value);
    Py_XDECREF(args);
    return NULL;
}

static tt_py_held tt_py_caught(void) {
    if (tt_unwinding) tt_py_raise();
    return tt_py_hold();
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
