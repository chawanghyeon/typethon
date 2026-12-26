#define PyExc_CancelledError PyExc_BaseException
#define PyExc_DecimalException PyExc_ArithmeticError
#define PyExc_InvalidOperation PyExc_ArithmeticError
#define PyExc_DivisionByZero PyExc_ZeroDivisionError
#define PyExc_Overflow PyExc_ArithmeticError
#define PyExc_ZoneInfoNotFoundError PyExc_KeyError
#define PyExc_JSONDecodeError PyExc_ValueError
static PyObject *tt_py_group;
#define PyExc_ExceptionGroup tt_py_group

static PyObject **const tt_py_errors[] = {
    [TT_ARITHMETIC_ERROR] = &PyExc_ArithmeticError,
    [TT_ASSERTION_ERROR] = &PyExc_AssertionError,
    [TT_ATTRIBUTE_ERROR] = &PyExc_AttributeError,
    [TT_BASE_EXCEPTION] = &PyExc_BaseException,
    [TT_BROKEN_PIPE_ERROR] = &PyExc_BrokenPipeError,
    [TT_CONNECTION_ABORTED_ERROR] = &PyExc_ConnectionAbortedError,
    [TT_CONNECTION_ERROR] = &PyExc_ConnectionError,
    [TT_CONNECTION_REFUSED_ERROR] = &PyExc_ConnectionRefusedError,
    [TT_CONNECTION_RESET_ERROR] = &PyExc_ConnectionResetError,
    [TT_E_O_F_ERROR] = &PyExc_EOFError,
    [TT_IMPORT_ERROR] = &PyExc_ImportError,
    [TT_CANCELLED_ERROR] = &PyExc_CancelledError,
    [TT_EXCEPTION] = &PyExc_Exception,
    [TT_FILE_EXISTS_ERROR] = &PyExc_FileExistsError,
    [TT_FILE_NOT_FOUND_ERROR] = &PyExc_FileNotFoundError,
    [TT_GENERATOR_EXIT] = &PyExc_GeneratorExit,
    [TT_INDEX_ERROR] = &PyExc_IndexError,
    [TT_IS_A_DIRECTORY_ERROR] = &PyExc_IsADirectoryError,
    [TT_KEYBOARD_INTERRUPT] = &PyExc_KeyboardInterrupt,
    [TT_KEY_ERROR] = &PyExc_KeyError,
    [TT_LOOKUP_ERROR] = &PyExc_LookupError,
    [TT_MEMORY_ERROR] = &PyExc_MemoryError,
    [TT_NOT_A_DIRECTORY_ERROR] = &PyExc_NotADirectoryError,
    [TT_NOT_IMPLEMENTED_ERROR] = &PyExc_NotImplementedError,
    [TT_O_S_ERROR] = &PyExc_OSError,
    [TT_OVERFLOW_ERROR] = &PyExc_OverflowError,
    [TT_PERMISSION_ERROR] = &PyExc_PermissionError,
    [TT_PROCESS_LOOKUP_ERROR] = &PyExc_ProcessLookupError,
    [TT_BLOCKING_I_O_ERROR] = &PyExc_BlockingIOError,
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
    [TT_SYNTAX_ERROR] = &PyExc_SyntaxError,
    [TT_J_S_O_N_DECODE_ERROR] = &PyExc_JSONDecodeError,
    [TT_WARNING] = &PyExc_Warning,
    [TT_USER_WARNING] = &PyExc_UserWarning,
    [TT_DEPRECATION_WARNING] = &PyExc_DeprecationWarning,
    [TT_PENDING_DEPRECATION_WARNING] = &PyExc_PendingDeprecationWarning,
    [TT_RUNTIME_WARNING] = &PyExc_RuntimeWarning,
    [TT_SYNTAX_WARNING] = &PyExc_SyntaxWarning,
    [TT_FUTURE_WARNING] = &PyExc_FutureWarning,
    [TT_IMPORT_WARNING] = &PyExc_ImportWarning,
    [TT_UNICODE_WARNING] = &PyExc_UnicodeWarning,
    [TT_BYTES_WARNING] = &PyExc_BytesWarning,
    [TT_RESOURCE_WARNING] = &PyExc_ResourceWarning,
    [TT_ENCODING_WARNING] = &PyExc_EncodingWarning,
    [TT_BASE_EXCEPTION_GROUP] = &PyExc_BaseExceptionGroup,
    [TT_EXCEPTION_GROUP] = &PyExc_ExceptionGroup,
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

typedef struct {
    tt_suspended was;
    tt_text *into;
    tt_py_held held;
} tt_py_aside;

static tt_py_aside tt_py_put_aside(void) {
    tt_py_aside kept = {.was = {tt_unwinding, tt_raised}, .into = tt_capture(NULL), .held = tt_py_hold()};
    tt_raised = (tt_exception){0};
    tt_unwinding = false;
    return kept;
}

static void tt_py_take_back(tt_py_aside kept) {
    tt_py_unhold(kept.held);
    tt_capture(kept.into);
    tt_close_end(kept.was);
}

static void tt_py_let_go(PyObject *o) {
    tt_py_aside kept = tt_py_put_aside();
    Py_DECREF(o);
    tt_py_take_back(kept);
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
        if (type == PyExc_GeneratorExit) break;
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
    if (!PyLong_Check(e->myerrno)) return;
    int64_t code = PyLong_AsLongLong(e->myerrno);
    if (PyErr_Occurred()) return;
    tt_raised.key = TT_ERRNO_KEY;
    tt_raised.key_int = code;
    if (!e->filename || !PyUnicode_Check(e->filename)) return;
    tt_raised.key = TT_PATH_KEY;
    tt_py_tell_str(&tt_raised.key_str, e->filename);
}

static bool tt_py_find_group(void) {
    PyObject *builtins = PyEval_GetBuiltins();
    tt_py_group = builtins ? Py_XNewRef(PyDict_GetItemString(builtins, "ExceptionGroup")) : NULL;
    return tt_py_group != NULL;
}

static void tt_py_pass_as(PyObject *value, tt_error code);

static void tt_py_tell_group(PyObject *value) {
    PyObject *message = PyObject_GetAttrString(value, "message");
    PyObject *given = PyObject_GetAttrString(value, "exceptions");
    int64_t n = given && PyTuple_Check(given) ? PyTuple_GET_SIZE(given) : 0;
    tt_exception whole = tt_take();
    whole.key = TT_GROUP_KEY;
    tt_keep(&whole.key_str, tt_no_str(), 0);
    if (message) tt_py_tell_str(&whole.key_str, message);
    if (n) whole.parts = tt_group_room(n);
    while (whole.parts_len < n) {
        PyObject *part = PyTuple_GET_ITEM(given, whole.parts_len);
        tt_unwinding = false;
        tt_py_pass_as(Py_NewRef(part), tt_py_code(part));
        tt_exception told = tt_take();
        tt_release_link(&told.context);
        whole.parts[whole.parts_len++] = told;
    }
    tt_raised = whole;
    tt_unwinding = true;
    Py_XDECREF(message);
    Py_XDECREF(given);
}

static void tt_py_told(PyObject *value, tt_error code) {
    PyObject *said = code == TT_PYTHON_ERROR ? NULL : PyObject_Str(value);
    Py_ssize_t n = 0;
    const char *p = said ? PyUnicode_AsUTF8AndSize(said, &n) : NULL;
    tt_raise_str(code, tt_str_view(p ? p : "", n), 0);
    PyErr_Clear();
    Py_XDECREF(said);
    if (code == TT_PYTHON_ERROR) return;
    if (code == TT_EXCEPTION_GROUP || code == TT_BASE_EXCEPTION_GROUP) {
        tt_py_tell_group(value);
        PyErr_Clear();
        return;
    }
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

static bool tt_py_put(PyObject *o, const char *name, PyObject *value) {
    PyObject *was = PyObject_GetAttrString(o, name);
    if (!was) PyErr_Clear();
    bool alike = was && value && tt_py_alike(was, value);
    if (alike) Py_CLEAR(value);
    Py_XDECREF(was);
    return alike || tt_py_set(o, name, value);
}

static PyObject *tt_py_fields_of(PyObject *o, const char *const *names) {
    PyObject *held = PyList_New(0);
    for (; held && *names; names++) {
        PyObject *item = PyObject_GetAttrString(o, *names);
        if (!item || PyList_Append(held, item) < 0) Py_CLEAR(held);
        Py_XDECREF(item);
    }
    PyObject *items = held ? PyList_AsTuple(held) : NULL;
    Py_XDECREF(held);
    return items;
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

static PyObject *tt_py_chained(tt_exception *e);

static PyObject *tt_py_grouped(PyObject *type, tt_exception *e) {
    PyObject *message = tt_py_from_utf8(e->key_str), *parts = PyList_New(0), *o = NULL;
    bool ok = message && parts;
    for (int64_t i = 0; ok && i < e->parts_len; i++) {
        PyObject *part = tt_py_chained(&e->parts[i]);
        ok = part && PyList_Append(parts, part) == 0;
        Py_XDECREF(part);
    }
    if (ok && e->key_int) Py_SETREF(parts, PyList_AsTuple(parts));
    if (ok && parts) o = PyObject_CallFunctionObjArgs(type, message, parts, NULL);
    Py_XDECREF(message);
    Py_XDECREF(parts);
    return o;
}

static PyObject *tt_py_alone(tt_exception *e) {
    if (e->outside && (e->error < TT_USER || !e->data)) return Py_NewRef((PyObject *)e->outside);
    PyObject *type = e->error >= TT_USER ? tt_py_user_errors[e->error - TT_USER] : *tt_py_errors[e->error];
    if (e->error == TT_UNICODE_DECODE_ERROR || e->error == TT_UNICODE_ENCODE_ERROR) type = PyExc_UnicodeError;
    if (e->error >= TT_USER && e->data) return tt_py_user_thrown[e->error - TT_USER](type, e);
    if (e->key == TT_GROUP_KEY) return tt_py_grouped(type, e);
    tt_settle_text(e);
    if (e->key == TT_NO_ARGS) return PyObject_CallNoArgs(type);
    PyObject *value = tt_py_raised(e), *o = value ? PyObject_CallOneArg(type, value) : NULL;
    Py_XDECREF(value);
    return o;
}

static bool tt_py_noted(PyObject *o, const tt_exception *e) {
    bool ok = true;
    for (int64_t i = 0; ok && i < e->notes_len; i++) {
        PyObject *r = PyObject_CallMethod(o, "add_note", "N", tt_py_from_utf8(e->notes[i]));
        ok = r != NULL;
        Py_XDECREF(r);
    }
    return ok;
}

static PyObject *tt_py_chained(tt_exception *e) {
    PyObject *o = tt_py_alone(e), *cause = NULL, *context = NULL;
    if (!o || o == e->outside) return o;
    bool same = e->cause && e->context && e->cause->serial == e->context->serial, ok = tt_py_noted(o, e);
    if (ok && e->cause) ok = (cause = tt_py_chained(e->cause)) != NULL;
    if (ok && e->context) ok = (context = same ? Py_NewRef(cause) : tt_py_chained(e->context)) != NULL;
    if (e->suppress) PyException_SetCause(o, cause);
    if (context) PyException_SetContext(o, context);
    if (!ok) Py_CLEAR(o);
    return o;
}

static void tt_py_throw(PyObject *o, const tt_exception *e) {
    PyObject *last = Py_NewRef(o);
    for (; e->context && !e->outside; e = e->context) Py_SETREF(last, PyException_GetContext(last));
    if (!e->outside) PyErr_SetObject((PyObject *)Py_TYPE(last), last);
    if (last != o || e->outside) {
        PyErr_Clear();
        tt_py_again(o);
    }
    Py_DECREF(last);
}

static PyObject *tt_py_raise(void) {
    tt_unwinding = false;
    tt_exception e = tt_take();
    PyObject *o = tt_py_chained(&e);
    if (o) tt_py_throw(o, &e);
    tt_drop_exception(&e);
    Py_XDECREF(o);
    return NULL;
}

static tt_py_held tt_py_caught(void) {
    if (tt_unwinding) tt_py_raise();
    return tt_py_hold();
}
