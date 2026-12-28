typedef struct {
    PyObject *o;
} tt_package;

static void tt_drop_package(tt_package *v) {
    if (v->o) tt_py_let_go(v->o);
    v->o = NULL;
}

static tt_package tt_copy_package(tt_package *v) { return (tt_package){Py_XNewRef(v->o)}; }

static bool tt_package_words(PyObject **into, const char *const *words, Py_ssize_t n) {
    if (*into) return true;
    PyObject *made = PyTuple_New(n);
    for (Py_ssize_t i = 0; made && i < n; i++) {
        PyObject *word = PyUnicode_InternFromString(words[i]);
        if (word) PyTuple_SET_ITEM(made, i, word);
        else Py_CLEAR(made);
    }
    *into = made;
    return made != NULL;
}

static void tt_package_release(PyObject **given, size_t n) {
    for (size_t i = 0; i < n; i++) Py_CLEAR(given[i]);
}

static PyObject *tt_package_member(PyObject *module, PyObject *name) {
    PyObject *names = PyTuple_Pack(1, name), *main = names ? PyImport_AddModule("__main__") : NULL;
    PyObject *found = main ? PyImport_ImportModuleLevelObject(module, PyModule_GetDict(main), NULL, names, 0) : NULL;
    Py_XDECREF(names);
    PyObject *member = found ? PyObject_GetAttr(found, name) : NULL;
    if (found && !member && PyErr_ExceptionMatches(PyExc_AttributeError)) {
        PyErr_Clear();
        PyObject *path = PyModule_GetFilenameObject(found);
        if (!path) PyErr_Clear();
        PyErr_Format(PyExc_ImportError, "cannot import name %R from %R (%S)", name, module, path ? path : Py_None);
        Py_XDECREF(path);
    }
    Py_XDECREF(found);
    return member;
}

static PyObject *tt_package_list(PyObject **given, Py_ssize_t n) {
    PyObject *made = PyList_New(n);
    for (Py_ssize_t i = 0; made && i < n; i++) PyList_SET_ITEM(made, i, Py_NewRef(given[i]));
    return made;
}

static PyObject *tt_package_tuple(PyObject **given, Py_ssize_t n) {
    PyObject *made = PyTuple_New(n);
    for (Py_ssize_t i = 0; made && i < n; i++) PyTuple_SET_ITEM(made, i, Py_NewRef(given[i]));
    return made;
}

static PyObject *tt_package_set(PyObject **given, Py_ssize_t n) {
    PyObject *made = PySet_New(NULL);
    for (Py_ssize_t i = 0; made && i < n; i++)
        if (PySet_Add(made, given[i]) < 0) Py_CLEAR(made);
    return made;
}

static PyObject *tt_package_dict(PyObject **given, Py_ssize_t n) {
    PyObject *made = PyDict_New();
    for (Py_ssize_t i = 0; made && i < n; i += 2)
        if (PyDict_SetItem(made, given[i], given[i + 1]) < 0) Py_CLEAR(made);
    return made;
}

static PyObject *tt_package_called(PyObject **given, size_t n, PyObject *words) {
    if (!tt_py_loading) return PyObject_Vectorcall(given[0], given + 1, n - 1, words);
    PyObject *globals = PyModule_GetDict(tt_py_loading);
    PyObject *framed = PyRun_String("lambda f, /, *a, **k: f(*a, **k)", Py_eval_input, globals, globals);
    PyObject *o = framed ? PyObject_Vectorcall(framed, given, n, words) : NULL;
    Py_XDECREF(framed);
    return o;
}

static PyObject *tt_package_method(PyObject *name, PyObject **given, size_t n, PyObject *words) {
    if (!tt_py_loading) return PyObject_VectorcallMethod(name, given, n, words);
    PyObject *method = PyObject_GetAttr(given[0], name);
    if (!method) return NULL;
    Py_SETREF(given[0], method);
    return tt_package_called(given, n, words);
}

static tt_py_bits tt_py_hand_out(const tt_call *kept);
static void tt_py_hand_back(const tt_call *kept, tt_py_bits alone);

typedef struct {
    tt_call kept;
    tt_py_bits alone;
} tt_visit;

static tt_visit tt_visit_begin(void) {
    tt_visit v = {.kept = tt_call_aside()};
    v.alone = tt_py_hand_out(&v.kept);
    return v;
}

static void tt_package_checked(tt_call kept) {
    bool failed = PyErr_Occurred() != NULL;
    tt_call_back(kept);
    if (failed) tt_py_pass();
}

static void tt_visit_end(tt_visit v) {
    tt_py_hand_back(&v.kept, v.alone);
    tt_package_checked(v.kept);
}

static int64_t tt_package_int(tt_package *v) {
    tt_visit visit = tt_visit_begin();
    PyObject *made = PyNumber_Long(v->o);
    int64_t r = made ? PyLong_AsLongLong(made) : 0;
    Py_XDECREF(made);
    tt_visit_end(visit);
    return r;
}

static double tt_package_float(tt_package *v) {
    tt_visit visit = tt_visit_begin();
    PyObject *made = PyNumber_Float(v->o);
    double r = made ? PyFloat_AS_DOUBLE(made) : 0.0;
    Py_XDECREF(made);
    tt_visit_end(visit);
    return r;
}

static bool tt_package_bool(tt_package *v) {
    tt_visit visit = tt_visit_begin();
    bool r = PyObject_IsTrue(v->o) > 0;
    tt_visit_end(visit);
    return r;
}

static tt_str tt_package_text(tt_package *v, PyObject *(*shown)(PyObject *)) {
    tt_visit visit = tt_visit_begin();
    PyObject *text = shown(v->o);
    Py_ssize_t n = 0;
    const char *p = text ? PyUnicode_AsUTF8AndSize(text, &n) : NULL;
    tt_str r = p ? tt_str_new(p, n) : tt_no_str();
    Py_XDECREF(text);
    tt_visit_end(visit);
    return r;
}

static void tt_print_package(tt_package *v) {
    tt_str text = tt_package_text(v, PyObject_Str);
    tt_print_str(&text);
    tt_drop_str(&text);
}

static PyObject *tt_package_reached(PyObject *o, const char *path) {
    Py_INCREF(o);
    while (o && *path) {
        size_t n = strcspn(path, ".");
        PyObject *name = PyUnicode_FromStringAndSize(path, (Py_ssize_t)n);
        Py_SETREF(o, name ? PyObject_GetAttr(o, name) : NULL);
        Py_XDECREF(name);
        path += path[n] ? n + 1 : n;
    }
    return o;
}

static PyObject *tt_py_chained(tt_exception *e), *tt_py_error_type(tt_error code, bool load);

static tt_package tt_package_raised(tt_exception *e) {
    tt_call kept = tt_call_aside();
    PyObject *o = tt_py_chained(e);
    tt_package_checked(kept);
    return (tt_package){o};
}

static bool tt_package_caught(tt_package *root, const char *path) {
    PyObject *raised = tt_raised.outside;
    if (!raised) raised = tt_py_error_type(tt_raised.error, false);
    if (!raised) return false;
    tt_call kept = tt_call_aside();
    PyObject *type = tt_package_reached(root->o, path);
    bool r = type && PyErr_GivenExceptionMatches(raised, type);
    bool failed = !type;
    Py_XDECREF(type);
    tt_call_back(kept);
    if (failed) tt_py_pass();
    return r;
}

static PyObject *tt_package_holds(PyObject *all, PyObject *item) {
    int found = PySequence_Contains(all, item);
    return found < 0 ? NULL : PyBool_FromLong(found);
}

static PyObject *tt_package_stored(int failed) {
    return failed ? NULL : Py_NewRef(Py_None);
}

static PyObject *tt_package_bound(PyObject *o, const char *name) {
    PyObject *line = Py_TYPE(o)->tp_mro;
    for (Py_ssize_t i = 0; line && i < PyTuple_GET_SIZE(line); i++) {
        PyObject *held = PyObject_GetAttrString(PyTuple_GET_ITEM(line, i), "__dict__");
        PyObject *found = held ? PyMapping_GetItemString(held, name) : NULL;
        Py_XDECREF(held);
        descrgetfunc bind = found ? Py_TYPE(found)->tp_descr_get : NULL;
        if (bind) Py_SETREF(found, bind(found, o, (PyObject *)Py_TYPE(o)));
        if (found || !PyErr_ExceptionMatches(PyExc_KeyError)) return found;
        PyErr_Clear();
    }
    return NULL;
}

typedef struct {
    const char *enter, *leave, *kind, *hint;
} tt_package_scope;

static const tt_package_scope tt_package_with = {
    "__enter__", "__exit__", "the context manager protocol", ". Did you mean to use 'with'?"};
static const tt_package_scope tt_package_async_with = {
    "__aenter__", "__aexit__", "the asynchronous context manager protocol", ". Did you mean to use 'async with'?"};

static bool tt_package_enters(PyObject *o, const tt_package_scope *scope) {
    PyObject *enter = tt_package_bound(o, scope->enter), *leave = tt_package_bound(o, scope->leave);
    bool both = enter && leave;
    Py_XDECREF(enter);
    Py_XDECREF(leave);
    PyErr_Clear();
    return both;
}

static void tt_package_misses(PyObject *o, const tt_package_scope *scope, bool leaving) {
    const char *missed = leaving ? scope->leave : scope->enter;
    if (TT_PYTHON < 314) {
        const char *before = leaving ? " (missed " : "", *after = leaving ? " method)" : "";
        PyErr_Format(PyExc_TypeError, "'%.200s' object does not support %s%s%s%s", Py_TYPE(o)->tp_name, scope->kind,
                     before, leaving ? missed : "", after);
        return;
    }
    const tt_package_scope *other = scope == &tt_package_with ? &tt_package_async_with : &tt_package_with;
    bool swapped = tt_package_enters(o, other);
    PyErr_Format(PyExc_TypeError, "'%T' object does not support %s (missed %s method)%s%s%s", o, scope->kind, missed,
                 swapped ? " but it supports " : "", swapped ? other->kind : "", swapped ? other->hint : "");
}

static PyObject *tt_package_special(PyObject *o, const tt_package_scope *scope, bool leaving) {
    PyObject *method = tt_package_bound(o, leaving ? scope->leave : scope->enter);
    if (method || PyErr_Occurred()) return method;
    tt_package_misses(o, scope, leaving);
    return NULL;
}

static PyObject *tt_package_enter(PyObject *o, const tt_package_scope *scope) {
    bool leave_first = TT_PYTHON >= 314;
    PyObject *first = tt_package_special(o, scope, leave_first);
    PyObject *second = first ? tt_package_special(o, scope, !leave_first) : NULL;
    PyObject *given = second ? PyObject_CallNoArgs(leave_first ? second : first) : NULL;
    Py_XDECREF(second);
    Py_XDECREF(first);
    return given;
}

static PyObject *tt_package_entered(PyObject *o) {
    PyObject *given = tt_package_enter(o, &tt_package_with);
    bool ok = given != NULL;
    Py_XDECREF(given);
    return ok ? Py_NewRef(o) : NULL;
}

static PyObject *tt_package_leave(
    PyObject *o, const tt_package_scope *scope, PyObject *type, PyObject *value, PyObject *trace) {
    PyObject *leave = tt_package_special(o, scope, true);
    PyObject *hides = leave ? PyObject_CallFunctionObjArgs(leave, type, value, trace, NULL) : NULL;
    Py_XDECREF(leave);
    return hides;
}

static PyObject *tt_package_told(tt_package *manager, const tt_package_scope *scope, tt_exception *e) {
    PyObject *value = tt_py_chained(e), *trace = value ? PyException_GetTraceback(value) : NULL;
    PyObject *type = value ? (PyObject *)Py_TYPE(value) : NULL;
    PyObject *hides = value ? tt_package_leave(manager->o, scope, type, value, trace ? trace : Py_None) : NULL;
    Py_XDECREF(trace);
    Py_XDECREF(value);
    return hides;
}

static bool tt_package_left(tt_package *manager, tt_exception *e) {
    tt_visit visit = tt_visit_begin();
    PyObject *hides = tt_package_told(manager, &tt_package_with, e);
    bool r = hides && PyObject_IsTrue(hides) > 0;
    Py_XDECREF(hides);
    tt_visit_end(visit);
    return r;
}

static tt_package tt_package_leaving(tt_package *manager, tt_exception *e) {
    tt_visit visit = tt_visit_begin();
    PyObject *hides = tt_package_told(manager, &tt_package_async_with, e);
    tt_visit_end(visit);
    return (tt_package){hides};
}

static void tt_package_closed(tt_package *manager) {
    tt_visit visit = tt_visit_begin();
    Py_XDECREF(tt_package_leave(manager->o, &tt_package_with, Py_None, Py_None, Py_None));
    tt_visit_end(visit);
}

static void tt_package_lost(void) {
    tt_raise(TT_RUNTIME_ERROR, "the `with` of a Python package hid an exception, and this function then has no value to return", 0);
}

static PyObject *tt_package_made(PyObject *o) {
    PyObject *made = PyExceptionClass_Check(o) ? PyObject_CallNoArgs(o) : Py_NewRef(o);
    if (!made || PyExceptionInstance_Check(made)) return made;
    PyErr_SetString(PyExc_TypeError, "exceptions must derive from BaseException");
    Py_DECREF(made);
    return NULL;
}

static void tt_package_thrown(tt_package *v) {
    tt_call kept = tt_call_aside();
    PyErr_SetObject((PyObject *)Py_TYPE(v->o), v->o);
    tt_package_checked(kept);
}

static void tt_package_defined(bool passed, const char *message) {
    if (passed) return;
    tt_call kept = tt_call_aside();
    PyErr_SetString(PyExc_NameError, message);
    tt_package_checked(kept);
}

static void tt_package_shown(const char *name, tt_package *v) {
    tt_call kept = tt_call_aside();
    if (tt_py_loading) PyModule_AddObjectRef(tt_py_loading, name, v->o);
    tt_package_checked(kept);
}
