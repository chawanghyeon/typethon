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

static void tt_package_checked(tt_call kept) {
    bool failed = PyErr_Occurred() != NULL;
    tt_call_back(kept);
    if (failed) tt_py_pass();
}

static int64_t tt_package_int(tt_package *v) {
    tt_call kept = tt_call_aside();
    PyObject *made = PyNumber_Long(v->o);
    int64_t r = made ? PyLong_AsLongLong(made) : 0;
    Py_XDECREF(made);
    tt_package_checked(kept);
    return r;
}

static double tt_package_float(tt_package *v) {
    tt_call kept = tt_call_aside();
    PyObject *made = PyNumber_Float(v->o);
    double r = made ? PyFloat_AS_DOUBLE(made) : 0.0;
    Py_XDECREF(made);
    tt_package_checked(kept);
    return r;
}

static bool tt_package_bool(tt_package *v) {
    tt_call kept = tt_call_aside();
    bool r = PyObject_IsTrue(v->o) > 0;
    tt_package_checked(kept);
    return r;
}

static tt_str tt_package_text(tt_package *v, PyObject *(*shown)(PyObject *)) {
    tt_call kept = tt_call_aside();
    PyObject *text = shown(v->o);
    Py_ssize_t n = 0;
    const char *p = text ? PyUnicode_AsUTF8AndSize(text, &n) : NULL;
    tt_str r = p ? tt_str_new(p, n) : tt_no_str();
    Py_XDECREF(text);
    tt_package_checked(kept);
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
    if (!raised && tt_raised.error < TT_USER) raised = tt_py_error_type(tt_raised.error, false);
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

static PyObject *tt_package_special(PyObject *o, const char *name) {
    PyObject *method = PyObject_GetAttrString((PyObject *)Py_TYPE(o), name);
    if (method || !PyErr_ExceptionMatches(PyExc_AttributeError)) return method;
    PyErr_Format(PyExc_TypeError, "'%.200s' object does not support the context manager protocol", Py_TYPE(o)->tp_name);
    return NULL;
}

static PyObject *tt_package_entered(PyObject *o) {
    PyObject *enter = tt_package_special(o, "__enter__"), *leave = enter ? tt_package_special(o, "__exit__") : NULL;
    PyObject *given = leave ? PyObject_CallOneArg(enter, o) : NULL;
    bool ok = given != NULL;
    Py_XDECREF(given);
    Py_XDECREF(leave);
    Py_XDECREF(enter);
    return ok ? Py_NewRef(o) : NULL;
}

static bool tt_package_leave(PyObject *o, PyObject *type, PyObject *value, PyObject *trace) {
    PyObject *leave = tt_package_special(o, "__exit__");
    PyObject *hides = leave ? PyObject_CallFunctionObjArgs(leave, o, type, value, trace, NULL) : NULL;
    bool r = hides && PyObject_IsTrue(hides) > 0;
    Py_XDECREF(hides);
    Py_XDECREF(leave);
    return r;
}

static bool tt_package_left(tt_package *manager, tt_exception *e) {
    tt_call kept = tt_call_aside();
    PyObject *value = tt_py_chained(e), *trace = value ? PyException_GetTraceback(value) : NULL;
    bool r = value && tt_package_leave(manager->o, (PyObject *)Py_TYPE(value), value, trace ? trace : Py_None);
    Py_XDECREF(trace);
    Py_XDECREF(value);
    tt_package_checked(kept);
    return r;
}

static void tt_package_closed(tt_package *manager) {
    tt_call kept = tt_call_aside();
    tt_package_leave(manager->o, Py_None, Py_None, Py_None);
    tt_package_checked(kept);
}

static void tt_package_lost(void) {
    tt_raise(TT_RUNTIME_ERROR, "the `with` of a Python package hid an exception, and this function then has no value to return", 0);
}

static void tt_package_thrown(tt_package *v) {
    tt_call kept = tt_call_aside();
    PyObject *made = PyExceptionClass_Check(v->o) ? PyObject_CallNoArgs(v->o) : Py_NewRef(v->o);
    if (made && PyExceptionInstance_Check(made)) PyErr_SetObject((PyObject *)Py_TYPE(made), made);
    if (made && !PyErr_Occurred()) PyErr_SetString(PyExc_TypeError, "exceptions must derive from BaseException");
    Py_XDECREF(made);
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
