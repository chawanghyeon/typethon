#define TT_PY_LINKS 50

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
    [TT_MODULE_NOT_FOUND_ERROR] = &PyExc_ModuleNotFoundError,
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
    [TT_BUFFER_ERROR] = &PyExc_BufferError,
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
    [TT_SYNTAX_ERROR] = &PyExc_SyntaxError,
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
    [TT_PYTHON_ERROR] = NULL,
};

typedef struct {
    tt_error code;
    const char *module, *name;
} tt_py_home;

static const tt_py_home *tt_py_homes;

static PyObject *tt_py_attribute(const char *module, const char *name, bool load) {
    PyObject *said = PyUnicode_FromString(module);
    PyObject *from = !said ? NULL : load ? PyImport_Import(said) : PyImport_GetModule(said);
    PyObject *found = from ? PyObject_GetAttrString(from, name) : NULL;
    Py_XDECREF(from);
    Py_XDECREF(said);
    if (!found) PyErr_Clear();
    return found;
}

static PyObject **tt_py_user_errors;

static PyObject *tt_py_error_type(tt_error code, bool load) {
    static PyObject *known[TT_PYTHON_ERROR + 1];
    if (code >= TT_USER) return tt_py_user_errors[code - TT_USER];
    if (tt_py_errors[code]) return *tt_py_errors[code];
    const tt_py_home *h = tt_py_homes;
    while (h->module && h->code != code) h++;
    if (!known[code] && h->module) known[code] = tt_py_attribute(h->module, h->name, load);
    return known[code] || !load ? known[code] : PyExc_Exception;
}

static PyObject *tt_py_from_utf8(tt_str s) { return PyUnicode_DecodeUTF8(s.ptr, s.len, "replace"); }

static const char tt_py_reading[] =
    "import ast, importlib, operator\n"
    "HOMES = {\n"
    "    'builtins': 'set frozenset', 'math': 'inf nan', 'decimal': 'Decimal', 'fractions': 'Fraction',\n"
    "    'uuid': 'UUID', 'pathlib': 'PosixPath PurePosixPath', 'zoneinfo': 'zoneinfo.ZoneInfo',\n"
    "    'datetime': 'datetime.date datetime.time datetime.datetime datetime.timedelta datetime.timezone '\n"
    "    'datetime.timezone.utc',\n"
    "}\n"
    "KNOWN = {name: module for module, names in HOMES.items() for name in names.split()}\n"
    "PARTS = {ast.Tuple: tuple, ast.List: list, ast.Set: set}\n"
    "def named(node):\n"
    "    name = ast.unparse(node)\n"
    "    module = KNOWN[name]\n"
    "    return operator.attrgetter(name.removeprefix(module + '.'))(importlib.import_module(module))\n"
    "def part(node):\n"
    "    if type(node) in PARTS:\n"
    "        return PARTS[type(node)](map(part, node.elts))\n"
    "    if isinstance(node, ast.Dict):\n"
    "        return dict(zip(map(part, node.keys), map(part, node.values)))\n"
    "    if isinstance(node, ast.Call):\n"
    "        return named(node.func)(*map(part, node.args), **{k.arg: part(k.value) for k in node.keywords})\n"
    "    if isinstance(node, (ast.Name, ast.Attribute)):\n"
    "        return named(node)\n"
    "    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):\n"
    "        return -part(node.operand)\n"
    "    return ast.literal_eval(node)\n"
    "def read(text):\n"
    "    return part(ast.parse(text, mode='eval').body)\n";

static PyObject *tt_py_named_in(const char *source, const char *name) {
    PyObject *names = PyDict_New(), *done = NULL, *found = NULL;
    if (names && PyDict_SetItemString(names, "__builtins__", PyEval_GetBuiltins()) == 0)
        done = PyRun_String(source, Py_file_input, names, names);
    if (done) found = Py_XNewRef(PyDict_GetItemString(names, name));
    Py_XDECREF(done);
    Py_XDECREF(names);
    return found;
}

static PyObject *tt_py_literal(tt_str written) {
    static PyObject *read;
    if (!read) read = tt_py_named_in(tt_py_reading, "read");
    PyObject *text = read ? tt_py_from_utf8(written) : NULL, *r = text ? PyObject_CallOneArg(read, text) : NULL;
    Py_XDECREF(text);
    return r;
}

static PyObject *tt_py_plain_text(PyObject *self, PyObject *none) {
    (void)none;
    return Py_BuildValue("(O(N))", &PyUnicode_Type, PyUnicode_FromObject(self));
}

static PyObject *tt_py_shown_as(tt_str text) {
    static PyObject *type;
    static PyMethodDef methods[] = {{"__reduce__", tt_py_plain_text, METH_NOARGS, NULL}, {NULL, NULL, 0, NULL}};
    static PyType_Slot slots[] = {{Py_tp_repr, (void *)PyObject_Str}, {Py_tp_methods, methods}, {0, NULL}};
    static PyType_Spec spec = {"typethon.str", 0, 0, Py_TPFLAGS_DEFAULT, slots};
    if (!type) type = PyType_FromSpecWithBases(&spec, (PyObject *)&PyUnicode_Type);
    PyObject *said = tt_py_from_utf8(text), *made = type && said ? PyObject_CallOneArg(type, said) : NULL;
    Py_XDECREF(said);
    return made;
}

static PyObject *tt_py_raised(const tt_exception *e) {
    if (e->key == TT_INT_KEY) return PyLong_FromLongLong(e->key_int);
    if (e->key == TT_BOOL_KEY) return PyBool_FromLong((long)e->key_int);
    if (e->key != TT_TUPLE_KEY) return tt_py_from_utf8(e->key == TT_STR_KEY ? e->key_str : e->text);
    PyObject *value = tt_py_literal(e->text);
    if (value) return value;
    PyErr_Clear();
    return tt_py_shown_as(e->text);
}

typedef PyObject *(*tt_py_thrown)(PyObject *type, tt_exception *e);
typedef bool (*tt_py_reader)(PyObject *value);

static const bool *tt_py_adopted;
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
    tt_call call;
    tt_py_held held;
} tt_py_aside;

static tt_py_aside tt_py_put_aside(void) { return (tt_py_aside){tt_call_aside(), tt_py_hold()}; }

static void tt_py_take_back(tt_py_aside kept) {
    tt_py_unhold(kept.held);
    tt_call_back(kept.call);
}

static void tt_py_let_go(PyObject *o) {
    tt_py_aside kept = tt_py_put_aside();
    Py_DECREF(o);
    tt_py_take_back(kept);
}

static tt_py_reader tt_py_reader_of(tt_error code) {
    return code >= TT_USER && tt_py_user_readers ? tt_py_user_readers[code - TT_USER] : NULL;
}

static tt_error tt_py_code_of(PyObject *type, bool whole) {
    for (int k = 0; tt_py_user_errors[k]; k++) {
        tt_error code = (tt_error)(TT_USER + k);
        if (type == tt_py_user_errors[k] && (whole || !tt_py_reader_of(code))) return code;
    }
    for (int k = 0; k < TT_PYTHON_ERROR; k++)
        if (type == tt_py_error_type((tt_error)k, false)) return (tt_error)k;
    return TT_PYTHON_ERROR;
}

static tt_error tt_py_code(PyObject *value, bool whole) {
    PyObject *mro = Py_TYPE(value)->tp_mro;
    for (Py_ssize_t i = 0; i < PyTuple_GET_SIZE(mro); i++) {
        PyObject *type = PyTuple_GET_ITEM(mro, i);
        tt_error code = tt_py_code_of(type, whole);
        if (code != TT_PYTHON_ERROR) return code;
    }
    return TT_PYTHON_ERROR;
}

static PyObject *tt_py_spelled(PyObject *text) {
    PyObject *said = PyUnicode_AsEncodedString(text, "utf-8", "backslashreplace");
    if (!said) PyErr_Clear();
    return said;
}

static void tt_py_tell_str(tt_str *into, PyObject *o) {
    PyObject *said = tt_py_spelled(o);
    if (said) tt_keep(into, tt_str_view(PyBytes_AS_STRING(said), PyBytes_GET_SIZE(said)), 0);
    Py_XDECREF(said);
}

static tt_str tt_py_error_name(PyObject *o) {
    tt_call kept = tt_call_aside();
    PyObject *name = PyType_GetName(Py_TYPE(o)), *said = name ? tt_py_spelled(name) : NULL;
    if (!said) PyErr_Clear();
    tt_str r = said ? tt_str_new(PyBytes_AS_STRING(said), PyBytes_GET_SIZE(said)) : tt_no_str();
    Py_XDECREF(name);
    Py_XDECREF(said);
    tt_call_back(kept);
    return r;
}

static bool tt_py_repr_outside(PyObject *o) {
    tt_call kept = tt_call_aside();
    PyObject *shown = PyObject_Repr(o), *said = shown ? tt_py_spelled(shown) : NULL;
    if (!said) PyErr_Clear();
    tt_call_back(kept);
    if (said) tt_out_put(PyBytes_AS_STRING(said), (size_t)PyBytes_GET_SIZE(said));
    Py_XDECREF(shown);
    Py_XDECREF(said);
    return said != NULL;
}

static const char *tt_py_strerror(PyObject *o, int number) {
    bool given = o && PyObject_TypeCheck(o, (PyTypeObject *)PyExc_OSError);
    PyObject *said = given ? ((PyOSErrorObject *)o)->strerror : NULL;
    const char *text = said && PyUnicode_Check(said) ? PyUnicode_AsUTF8(said) : NULL;
    if (!text) PyErr_Clear();
    return text ? text : strerror(number);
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

static PyObject *tt_py_ask(PyObject *o, const char *name) {
    tt_call kept = tt_call_aside();
    PyObject *found = name ? PyObject_GetAttrString(o, name) : PyOS_FSPath(o);
    if (!found) PyErr_Clear();
    tt_call_back(kept);
    return found;
}

static void tt_py_tell_os(PyOSErrorObject *e) {
    if (!PyLong_Check(e->myerrno)) return;
    int64_t code = PyLong_AsLongLong(e->myerrno);
    if (PyErr_Occurred()) return;
    tt_raised.key = TT_ERRNO_KEY;
    tt_raised.key_int = code;
    PyObject *path = e->filename ? tt_py_ask(e->filename, NULL) : NULL, *name = NULL;
    if (path && PyUnicode_FSDecoder(path, &name)) {
        tt_raised.key = TT_PATH_KEY;
        tt_py_tell_str(&tt_raised.key_str, name);
    }
    Py_XDECREF(name);
    Py_XDECREF(path);
}

static void tt_py_give_key(void (*raised)(void), void *key) {
    const tt_py_key *k = tt_py_keys;
    while (k && k->raised && k->raised != raised) k++;
    if (!k || !k->raised) return;
    tt_py_aside kept = tt_py_put_aside();
    PyObject *made = k->made(key), *args = made ? PyTuple_Pack(1, made) : NULL;
    if (!args) PyErr_Clear();
    if (tt_unwinding) tt_drop_raised();
    Py_XDECREF(made);
    tt_py_take_back(kept);
    tt_give(args);
}

static bool tt_py_find_group(void) {
    PyObject *builtins = PyEval_GetBuiltins();
    tt_py_group = builtins ? Py_XNewRef(PyDict_GetItemString(builtins, "ExceptionGroup")) : NULL;
    return tt_py_group != NULL;
}

static tt_exception tt_py_read_part(PyObject *value);

static void tt_py_tell_group(PyObject *value) {
    PyBaseExceptionGroupObject *group = (PyBaseExceptionGroupObject *)value;
    PyObject *given = Py_NewRef(group->excs);
    int64_t n = PyTuple_GET_SIZE(given);
    tt_exception whole = tt_take();
    whole.key = TT_GROUP_KEY;
    tt_keep(&whole.key_str, tt_no_str(), 0);
    tt_py_tell_str(&whole.key_str, group->msg);
    if (n) whole.parts = tt_group_room(n);
    while (whole.parts_len < n) {
        tt_exception told = tt_py_read_part(PyTuple_GET_ITEM(given, whole.parts_len));
        whole.parts[whole.parts_len++] = told;
    }
    tt_raised = whole;
    tt_unwinding = true;
    Py_XDECREF(given);
}

static PyObject *tt_py_said_while_handled(PyObject *value) {
    PyObject *handled = PyErr_GetHandledException();
    PyErr_SetHandledException(value);
    PyObject *said = PyObject_Str(value);
    PyErr_SetHandledException(handled);
    Py_XDECREF(handled);
    return said;
}

static void tt_py_told(PyObject *value, tt_error code) {
    PyObject *shown = code == TT_PYTHON_ERROR ? NULL : tt_py_said_while_handled(value);
    PyObject *said = shown ? tt_py_spelled(shown) : NULL;
    if (!shown) PyErr_Clear();
    tt_raise_str(code, said ? tt_str_view(PyBytes_AS_STRING(said), PyBytes_GET_SIZE(said)) : tt_no_str(), 0);
    Py_XDECREF(shown);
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

static void tt_py_read_notes(PyObject *value) {
    PyObject *notes = tt_py_ask(value, "__notes__");
    tt_py_walk w = notes && PyList_Check(notes) ? tt_py_walk_of(notes) : (tt_py_walk){.failed = true};
    while (tt_py_next_item(&w)) {
        tt_str said = {0};
        if (PyUnicode_Check(w.item)) tt_py_tell_str(&said, w.item);
        if (said.ptr) tt_keep_note(&tt_raised, &said);
        free(said.ptr);
    }
    PyErr_Clear();
    Py_XDECREF(notes);
}

static PyObject *tt_py_context(PyObject *o) {
    PyObject *context = PyException_GetContext(o);
    Py_XDECREF(context);
    return context;
}

static PyObject *tt_py_last(PyObject *from, PyObject *until) {
    PyObject *at = from, *slow = from, *next;
    for (bool odd = false; (next = tt_py_context(at)) && next != until && next != slow; odd = !odd) {
        at = next;
        if (odd) slow = tt_py_context(slow);
    }
    return at;
}

typedef struct {
    const void *from;
    void *made;
} tt_py_pair;

typedef struct {
    tt_py_pair *held;
    int64_t len, cap;
} tt_py_met;

static tt_py_pair *tt_py_meet(tt_py_met *met, int64_t base, const void *from) {
    for (int64_t k = met->len; k-- > base;)
        if (met->held[k].from == from) return &met->held[k];
    return NULL;
}

static int64_t tt_py_first_met(tt_py_met *met, const void *from) {
    if (met->len == met->cap) {
        met->cap = met->cap ? met->cap * 2 : 16;
        met->held = realloc(met->held, (size_t)met->cap * sizeof *met->held);
        if (!met->held) tt_out_of_memory();
    }
    met->held[met->len] = (tt_py_pair){from, NULL};
    return met->len++;
}

static TT_THREAD tt_py_met tt_py_links_read;

static void tt_py_forget_read(void) {
    while (tt_py_links_read.len) {
        tt_py_pair pair = tt_py_links_read.held[--tt_py_links_read.len];
        Py_DECREF((PyObject *)pair.from);
        tt_exception *made = pair.made;
        tt_release_link(&made);
    }
}

static tt_exception *tt_py_read_link(PyObject *value) {
    static TT_THREAD int depth;
    if (!value || depth > TT_PY_LINKS) return NULL;
    tt_py_pair *met = tt_py_meet(&tt_py_links_read, 0, value);
    if (met) return tt_share_link(met->made);
    int64_t at = tt_py_first_met(&tt_py_links_read, Py_NewRef(value));
    tt_exception was = tt_raised, *made = malloc(sizeof *made);
    if (!made) tt_out_of_memory();
    tt_raised = (tt_exception){0};
    depth++;
    *made = tt_py_read_part(value);
    depth--;
    tt_raised = was;
    tt_py_links_read.held[at].made = tt_share_link(made);
    if (!depth) tt_py_forget_read();
    return made;
}

static void tt_py_read_links(PyObject *value) {
    PyObject *cause = PyException_GetCause(value), *context = PyException_GetContext(value);
    tt_exception *given = tt_py_read_link(context);
    tt_release_link(&tt_raised.context);
    tt_raised.context = given;
    tt_raised.cause = tt_py_read_link(cause);
    tt_raised.suppress = ((PyBaseExceptionObject *)value)->suppress_context;
    Py_XDECREF(cause);
    Py_XDECREF(context);
}

static tt_error tt_py_tell(PyObject *value, tt_error code, PyObject **unread) {
    tt_py_reader read = tt_py_reader_of(code);
    if (read && !read(value)) {
        PyObject *wrong = tt_py_fetched();
        if (unread) *unread = wrong;
        else Py_DECREF(wrong);
        code = tt_py_code(value, false);
        read = NULL;
    }
    if (!read) tt_py_told(value, code);
    tt_raised.outside = value;
    return code;
}

static void tt_py_tell_whole(PyObject *value, tt_error code, PyObject **unread) {
    code = tt_py_tell(value, code, unread);
    tt_release_link(&tt_raised.context);
    if (code == TT_PYTHON_ERROR) return;
    tt_py_read_links(tt_raised.outside);
    tt_py_read_notes(tt_raised.outside);
}

static tt_exception tt_py_read_part(PyObject *value) {
    tt_unwinding = false;
    tt_py_tell_whole(Py_NewRef(value), tt_py_code(value, true), NULL);
    tt_unwinding = true;
    return tt_take();
}

static tt_exception tt_py_told_as(PyObject *value, tt_error code, PyObject **unread) {
    tt_call kept = tt_call_aside();
    tt_py_tell_whole(value, code, unread);
    tt_exception told = tt_raised;
    tt_raised = (tt_exception){0};
    tt_unwinding = false;
    tt_call_back(kept);
    return told;
}

static void tt_py_pass_as(PyObject *value, tt_error code) {
    tt_exception told = tt_py_told_as(value, code, NULL);
    tt_drop_raised();
    tt_raised = told;
    tt_unwinding = true;
}

static void tt_py_pass_value(PyObject *value) { tt_py_pass_as(value, tt_py_code(value, true)); }

static void tt_py_swap(tt_exception *e, tt_exception *told) {
    tt_exception was = *e;
    e->error = told->error;
    e->data = told->data;
    e->drop = told->drop;
    e->clone = told->clone;
    e->shown = told->shown;
    told->data = was.data;
    told->drop = was.drop;
    told->clone = was.clone;
    if (e != &tt_raised) return;
    e->text = told->text;
    e->key = told->key;
    e->key_int = told->key_int;
    e->key_str = told->key_str;
    told->text = was.text;
    told->key = was.key;
    told->key_str = was.key_str;
    if (!told->parts_len) return;
    e->parts = told->parts;
    e->parts_len = told->parts_len;
    told->parts = was.parts;
    told->parts_len = was.parts_len;
}

static bool tt_py_tell_again(tt_exception *e, tt_error error) {
    PyObject *value = (PyObject *)e->outside, *wrong = NULL;
    tt_exception told = tt_py_told_as(Py_NewRef(value), error, &wrong);
    if (!wrong) tt_py_swap(e, &told);
    tt_drop_exception(&told);
    if (wrong && e == &tt_raised && !tt_py_adopted[error - TT_USER]) {
        PyException_SetContext(wrong, Py_NewRef(value));
        tt_py_pass_value(wrong);
        return false;
    }
    Py_XDECREF(wrong);
    return !wrong;
}

static bool tt_py_is_also(const tt_exception *e, tt_error error) {
    PyObject *type = error == TT_PYTHON_ERROR ? NULL : tt_py_error_type(error, false);
    if (!type || !PyErr_GivenExceptionMatches((PyObject *)e->outside, type)) return false;
    bool reads = tt_py_reader_of(error) != NULL;
    if (e != &tt_raised && reads && e->data) return false;
    if (!reads && (e != &tt_raised || !tt_py_reader_of(e->error))) return true;
    return tt_py_tell_again((tt_exception *)e, error);
}

static void tt_py_pass(void) { tt_py_pass_value(tt_py_fetched()); }

static PyObject *tt_py_called(PyObject *callee, PyObject **given, size_t n, bool ok) {
    PyObject *r = ok ? PyObject_Vectorcall(callee, given, n, NULL) : NULL;
    for (size_t k = 0; k < n; k++) Py_XDECREF(given[k]);
    return r;
}

static bool tt_py_same_callable(void *a, void *b) {
    bool methods = PyMethod_Check((PyObject *)a) && PyMethod_Check((PyObject *)b);
    if (!methods && !(PyCFunction_Check((PyObject *)a) && PyCFunction_Check((PyObject *)b))) return a == b;
    tt_call kept = tt_call_aside();
    PyObject *same = PyObject_RichCompare((PyObject *)a, (PyObject *)b, Py_EQ);
    if (!same) PyErr_Clear();
    Py_XDECREF(same);
    tt_call_back(kept);
    return same == Py_True;
}

static bool tt_py_stdout_has(const char *member, int line) {
    PyObject *held = PySys_GetObject("stdout");
    if (held && held != Py_None) return true;
    if (held) tt_raise_said(TT_ATTRIBUTE_ERROR, line, "'NoneType' object has no attribute '%s'", member);
    else tt_raise(TT_ATTRIBUTE_ERROR, "module 'sys' has no attribute 'stdout'", line);
    return false;
}

static size_t tt_py_write(const char *p, size_t n) {
    if (tt_unwinding) return n;
    tt_call kept = tt_leave_begin();
    Py_ssize_t used = 0;
    PyObject *text = PyUnicode_DecodeUTF8Stateful(p, (Py_ssize_t)n, NULL, &used);
    PyObject *out = text ? Py_XNewRef(PySys_GetObject("stdout")) : NULL;
    bool lost = text && !out, cut = text && n > 0 && PyUnicode_GET_LENGTH(text) == 0;
    bool skip = lost || cut || out == Py_None;
    PyObject *r = skip ? Py_NewRef(Py_None) : text ? PyObject_CallMethod(out, "write", "O", text) : NULL;
    Py_XDECREF(out);
    Py_XDECREF(text);
    Py_XDECREF(r);
    tt_leave_end(kept);
    if (lost) tt_raise(TT_RUNTIME_ERROR, "lost sys.stdout", 0);
    if (r) return (size_t)used;
    tt_py_pass_as(tt_py_fetched(), TT_PYTHON_ERROR);
    return n;
}

static void tt_py_flush(void) {
    if (tt_unwinding) return;
    tt_call kept = tt_leave_begin();
    PyObject *out = Py_XNewRef(PySys_GetObject("stdout"));
    PyObject *r = !out || out == Py_None ? Py_NewRef(Py_None) : PyObject_CallMethod(out, "flush", NULL);
    Py_XDECREF(out);
    Py_XDECREF(r);
    tt_leave_end(kept);
    if (!r) tt_py_pass_as(tt_py_fetched(), TT_PYTHON_ERROR);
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

static PyObject *tt_py_instance_of(PyObject *type, PyObject *args) {
    PyObject *o = args ? ((PyTypeObject *)type)->tp_new((PyTypeObject *)type, args, NULL) : NULL;
    if (o && !tt_py_start(o, args)) Py_CLEAR(o);
    Py_XDECREF(args);
    return o;
}

static PyObject *tt_py_instance(PyObject *type, tt_str text, tt_str form) {
    return tt_py_instance_of(type, tt_py_args(text, form));
}

static PyObject *tt_py_library_instance(PyObject *type, tt_str text, tt_str form) {
    bool numbered = PyType_IsSubtype((PyTypeObject *)type, (PyTypeObject *)PyExc_OSError);
    return tt_py_instance(type, text, numbered ? tt_no_str() : form);
}

static bool tt_py_set(PyObject *o, const char *name, PyObject *value) {
    bool ok = value && PyObject_SetAttrString(o, name, value) == 0;
    Py_XDECREF(value);
    return ok;
}

static bool tt_py_put(PyObject *o, const char *name, PyObject *value) {
    if (!value) return false;
    PyObject *was = PyObject_GetAttrString(o, name);
    if (!was) PyErr_Clear();
    bool alike = was && tt_py_alike(was, value);
    if (alike) Py_CLEAR(value);
    Py_XDECREF(was);
    return alike || tt_py_set(o, name, value);
}

static bool tt_py_put_installed(PyObject *o, const char *name, PyObject *value) {
    if (value || !PyErr_ExceptionMatches(PyExc_ModuleNotFoundError)) return tt_py_put(o, name, value);
    PyErr_Clear();
    return true;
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

static bool tt_py_told_args(PyObject *o, const char *const *names, tt_str text) {
    PyObject *was = PyObject_GetAttrString(o, "args"), *said = tt_py_from_utf8(text), *shown = NULL;
    bool ok = was && said && tt_py_set(o, "args", tt_py_fields_of(o, names)) && (shown = PyObject_Str(o));
    if (ok && !tt_py_alike(shown, said)) ok = PyObject_SetAttrString(o, "args", was) == 0;
    Py_XDECREF(shown);
    Py_XDECREF(said);
    Py_XDECREF(was);
    return ok;
}

static PyObject *tt_py_given(PyObject *o, const char *name, PyObject *empty) {
    PyObject *found = PyObject_GetAttrString(o, name);
    if (found == Py_None) Py_SETREF(found, Py_XNewRef(empty));
    Py_XDECREF(empty);
    return found;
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

static PyObject *tt_py_add_exception(PyObject *m, const char *qualified, const char *doc, PyObject *base, bool exported) {
    PyObject *type = PyErr_NewExceptionWithDoc(qualified, doc, base, NULL);
    if (type && exported && PyModule_AddObjectRef(m, strrchr(qualified, '.') + 1, type) < 0) Py_CLEAR(type);
    return type;
}

static PyObject *tt_py_add_derived(PyObject *m, const char *qualified, const char *doc, PyObject *bases, bool exported) {
    PyObject *type = bases ? tt_py_add_exception(m, qualified, doc, bases, exported) : NULL;
    Py_XDECREF(bases);
    return type;
}

static PyObject *tt_py_chained(tt_exception *e);

static void tt_py_forget_raised(PyObject *capsule) {
    tt_exception *e = PyCapsule_GetPointer(capsule, NULL);
    tt_release_link(&e);
}

static PyObject *tt_py_raised_values(void) {
    static PyObject *values;
    if (!values) values = PyDict_New();
    return values;
}

static bool tt_py_keep_raised(PyObject *o, const tt_exception *e) {
    PyObject *values = tt_py_raised_values(), *key = PyLong_FromVoidPtr(o), *left = NULL;
    PyObject *ends = tt_py_attribute("weakref", "finalize", true), *pop = NULL;
    tt_exception *kept = tt_clone_node(e);
    tt_release_chain(kept);
    PyObject *capsule = PyCapsule_New(kept, NULL, tt_py_forget_raised);
    if (!capsule) tt_release_link(&kept);
    if (values && key && ends && capsule) pop = PyObject_GetAttrString(values, "pop");
    if (pop) left = PyObject_CallFunctionObjArgs(ends, o, pop, key, Py_None, NULL);
    bool ok = left && PyObject_SetItem(values, key, capsule) == 0;
    Py_XDECREF(left);
    Py_XDECREF(pop);
    Py_XDECREF(capsule);
    Py_XDECREF(ends);
    Py_XDECREF(key);
    return ok;
}

static PyObject *tt_py_kept_of(PyObject *o, const char *name) {
    PyObject *values = tt_py_raised_values(), *key = PyLong_FromVoidPtr(o);
    PyObject *capsule = values && key ? PyObject_GetItem(values, key) : NULL;
    Py_XDECREF(key);
    if (capsule) return capsule;
    PyErr_Format(PyExc_TypeError, "%s has a field that Python cannot give, so the module takes back only one it raised itself", name);
    return NULL;
}

static void *tt_py_raise_kept(PyObject *capsule) {
    tt_reraise(PyCapsule_GetPointer(capsule, NULL));
    Py_DECREF(capsule);
    return tt_raised.data;
}

static PyObject *tt_py_derived(PyObject *from, PyObject *parts) {
    PyObject *o = PyObject_CallMethod(from, "derive", "(O)", parts), *trace = NULL;
    if (o && !PyObject_TypeCheck(o, (PyTypeObject *)PyExc_BaseExceptionGroup)) {
        PyErr_SetString(PyExc_TypeError, "derive must return an instance of BaseExceptionGroup");
        Py_CLEAR(o);
    }
    if (o) trace = PyException_GetTraceback(from);
    if (trace) PyException_SetTraceback(o, trace);
    Py_XDECREF(trace);
    return o;
}

static PyObject *tt_py_grouped(PyObject *type, tt_exception *e) {
    PyObject *message = tt_py_from_utf8(e->key_str), *parts = PyList_New(0), *o = NULL;
    bool ok = message && parts;
    for (int64_t i = 0; ok && i < e->parts_len; i++) {
        PyObject *part = tt_py_chained(&e->parts[i]);
        ok = part && PyList_Append(parts, part) == 0;
        Py_XDECREF(part);
    }
    if (ok && e->key_int) Py_SETREF(parts, PyList_AsTuple(parts));
    if (ok && parts && e->given) o = tt_py_derived((PyObject *)e->given, parts);
    else if (ok && parts) o = PyObject_CallFunctionObjArgs(type, message, parts, NULL);
    Py_XDECREF(message);
    Py_XDECREF(parts);
    return o;
}

static PyObject *tt_py_alone(tt_exception *e) {
    if (e->outside && (e->error < TT_USER || !e->data)) return Py_NewRef((PyObject *)e->outside);
    PyObject *type = tt_py_error_type(e->error, true);
    if (e->error >= TT_USER && e->data) return tt_py_user_thrown[e->error - TT_USER](type, e);
    if (e->key == TT_GROUP_KEY) return tt_py_grouped(type, e);
    if (e->given) return PyObject_CallObject(type, (PyObject *)e->given);
    tt_settle_text(e);
    if (e->key == TT_NO_ARGS) return PyObject_CallNoArgs(type);
    bool adopted = e->error >= TT_USER && tt_py_adopted[e->error - TT_USER];
    PyObject *value = tt_py_raised(e), *o = NULL;
    if (value) o = adopted ? tt_py_instance_of(type, PyTuple_Pack(1, value)) : PyObject_CallOneArg(type, value);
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

static TT_THREAD tt_py_met tt_py_given_links;

static PyObject *tt_py_with_links(tt_exception *e, int64_t base);

static PyObject *tt_py_given_link(tt_exception *node, int64_t base) {
    if (!node->shares) return tt_py_with_links(node, base);
    tt_py_pair *met = tt_py_meet(&tt_py_given_links, base, node);
    if (met) return Py_XNewRef((PyObject *)met->made);
    int64_t at = tt_py_first_met(&tt_py_given_links, node);
    PyObject *o = tt_py_with_links(node, base);
    tt_py_given_links.held[at].made = Py_XNewRef(o);
    return o;
}

static void tt_py_traced(PyObject *o, tt_trace *t);

static PyObject *tt_py_with_links(tt_exception *e, int64_t base) {
    PyObject *o = tt_py_alone(e), *cause = NULL, *context = NULL;
    if (o && PyExceptionInstance_Check(o)) tt_py_traced(o, &e->trace);
    if (!o || o == e->outside) return o;
    if (!PyExceptionInstance_Check(o)) {
        PyErr_Format(PyExc_TypeError, "exceptions must derive from BaseException, not %.200s", Py_TYPE(o)->tp_name);
        Py_DECREF(o);
        return NULL;
    }
    bool same = e->cause && e->context && e->cause->serial == e->context->serial, ok = tt_py_noted(o, e);
    if (ok && e->cause) ok = (cause = tt_py_given_link(e->cause, base)) != NULL;
    if (ok && e->context) ok = (context = same ? Py_NewRef(cause) : tt_py_given_link(e->context, base)) != NULL;
    if (e->suppress) PyException_SetCause(o, cause);
    if (context) PyException_SetContext(o, context);
    if (!ok) Py_CLEAR(o);
    return o;
}

static PyObject *tt_py_chained(tt_exception *e) {
    int64_t base = tt_py_given_links.len;
    PyObject *o = tt_py_with_links(e, base);
    while (tt_py_given_links.len > base) Py_XDECREF((PyObject *)tt_py_given_links.held[--tt_py_given_links.len].made);
    return o;
}

static void tt_py_link(PyObject *value, PyObject *context) {
    PyObject *last = context ? tt_py_last(context, value) : NULL;
    if (last && tt_py_context(last) == value) PyException_SetContext(last, NULL);
    PyException_SetContext(value, context);
}

#ifdef TT_TRACK_CONTEXT
static PyObject *tt_py_made_within(tt_exception *e) {
    PyObject *o = tt_py_chained(e), *outer = PyErr_GetHandledException(), *last = o ? tt_py_last(o, NULL) : NULL;
    if (last && outer && outer != last && !tt_py_context(last)) tt_py_link(last, Py_NewRef(outer));
    Py_XDECREF(outer);
    return o;
}

static void tt_py_show_handled(tt_call *c) {
    tt_exception *e = c->handled[c->handled_len - 1].item;
    tt_py_held held = tt_py_hold();
    if (!e->outside) e->outside = tt_py_made_within(e);
    if (e->outside) {
        PyThreadState *state = PyThreadState_Get();
        c->seen = malloc(sizeof *c->seen);
        if (!c->seen) tt_out_of_memory();
        *c->seen = (_PyErr_StackItem){Py_NewRef((PyObject *)e->outside), state->exc_info};
        state->exc_info = c->seen;
    }
    tt_py_unhold(held);
}
#endif

static void tt_py_linked(void *o, tt_exception *link, bool cause) {
    tt_py_aside kept = tt_py_put_aside();
    PyObject *made = link ? tt_py_chained(link) : NULL;
    if (link && !made) PyErr_Clear();
    else if (made == o) Py_DECREF(made);
    else if (cause) PyException_SetCause((PyObject *)o, made);
    else tt_py_link((PyObject *)o, made);
    tt_py_take_back(kept);
}

static void tt_py_noting(void *o, tt_str *note) {
    tt_py_aside kept = tt_py_put_aside();
    PyObject *said = tt_py_from_utf8(*note), *r = said ? PyObject_CallMethod((PyObject *)o, "add_note", "O", said) : NULL;
    if (!r) PyErr_Clear();
    Py_XDECREF(r);
    Py_XDECREF(said);
    tt_py_take_back(kept);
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
