static tt_JsonTree tt_py_json_constant(tt_str text) { return tt_tree_of(&text, 0); }

static bool tt_py_is_json(PyObject *o) {
    bool number = PyBool_Check(o) || PyLong_Check(o) || PyFloat_Check(o);
    return o == Py_None || number || PyUnicode_Check(o) || PyList_Check(o) || PyDict_Check(o);
}

static int tt_py_json_tree(const tt_py_at *at, PyObject *o, tt_JsonTree *out);

static int tt_py_json_int(PyObject *o, tt_JsonTree *out) {
    int over = 0;
    long long v = PyLong_AsLongLongAndOverflow(o, &over);
    *out = tt_any_int(v);
    if (!over) return !(v == -1 && PyErr_Occurred());
    PyObject *shown = PyLong_Type.tp_repr(o);
    Py_ssize_t n = 0;
    const char *digits = shown ? PyUnicode_AsUTF8AndSize(shown, &n) : NULL;
    if (digits) *out = tt_any_string(TT_JSON_INT, digits, n);
    Py_XDECREF(shown);
    return digits != NULL;
}

static int tt_py_json_str(const tt_py_at *at, PyObject *o, tt_JsonTree *out) {
    tt_str s;
    if (!tt_py_str(at, o, &s)) return 0;
    *out = tt_any_text_of(&s);
    return 1;
}

static int tt_py_json_list(const tt_py_at *at, PyObject *o, tt_JsonTree *out) {
    *out = tt_any_room(TT_JSON_LIST, 0);
    for (Py_ssize_t i = 0; i < PyList_GET_SIZE(o); i++) {
        tt_py_at in = {.up = at, .item = i};
        tt_JsonTree item = {0};
        int ok = tt_py_json_tree(&in, PyList_GET_ITEM(o, i), &item);
        tt_any_append(out, item);
        if (!ok) return 0;
    }
    return 1;
}

static int tt_py_json_dict(const tt_py_at *at, PyObject *o, tt_JsonTree *out) {
    Py_ssize_t pos = 0;
    PyObject *k, *x;
    *out = tt_any_room(TT_JSON_OBJECT, 0);
    while (PyDict_Next(o, &pos, &k, &x)) {
        tt_py_at key = {.up = at, .step = "key", .key = k}, in = {.up = at, .step = "value of key", .key = k};
        tt_JsonTree name = {0}, item = {0};
        if (!tt_py_json_str(&key, k, &name)) return 0;
        int ok = tt_py_json_tree(&in, x, &item);
        tt_any_set(out, &name, item);
        tt_drop_JsonTree(&name);
        if (!ok) return 0;
    }
    return 1;
}

static int tt_py_json_tree(const tt_py_at *at, PyObject *o, tt_JsonTree *out) {
    *out = (tt_JsonTree){0};
    if (o == Py_None) return 1;
    if (PyBool_Check(o)) *out = tt_any_bool(o == Py_True);
    else if (PyFloat_Check(o)) *out = tt_any_float(PyFloat_AS_DOUBLE(o));
    if (PyBool_Check(o) || PyFloat_Check(o)) return 1;
    if (PyLong_Check(o)) return tt_py_json_int(o, out);
    if (PyUnicode_Check(o)) return tt_py_json_str(at, o, out);
    if (!PyList_Check(o) && !PyDict_Check(o)) return tt_py_wrong(at, "a JSON value", o);
    if (Py_EnterRecursiveCall(" while reading a JSON value")) return 0;
    int ok = PyList_Check(o) ? tt_py_json_list(at, o, out) : tt_py_json_dict(at, o, out);
    Py_LeaveRecursiveCall();
    return ok;
}

static int tt_py_twin_into_C_JsonValue(const tt_py_at *at, PyObject *o, PyObject *cls, tt_C_JsonValue *out) {
    (void)cls;
    tt_JsonTree made;
    int ok = tt_py_json_tree(at, o, &made);
    if (ok) *out = (tt_C_JsonValue){.f_tree = made};
    else tt_drop_JsonTree(&made);
    return ok;
}

static PyObject *tt_py_json_of(const tt_json *n, int64_t tuples);

static PyObject *tt_py_json_text(const tt_json *n) { return PyUnicode_DecodeUTF8(n->ptr, n->len, NULL); }

static PyObject *tt_py_json_number(const tt_json *n) {
    if (n->kind == TT_JSON_FLOAT) return PyFloat_FromDouble(n->f);
    if (!n->big) return PyLong_FromLongLong(n->i);
    PyObject *text = tt_py_json_text(n), *r = text ? PyLong_FromUnicodeObject(text, 10) : NULL;
    Py_XDECREF(text);
    return r;
}

static PyObject *tt_py_json_items(const tt_json *n, int64_t tuples) {
    PyObject *r = tuples == 2 ? PyTuple_New(n->len) : PyList_New(n->len);
    for (int64_t i = n->len; r && i-- > 0;) {
        tt_json item = tt_json_at(n, i);
        PyObject *x = tt_py_json_of(&item, tuples == 1 ? 3 : 0);
        if (!x) Py_CLEAR(r);
        else if (tuples == 2) PyTuple_SET_ITEM(r, i, x);
        else PyList_SET_ITEM(r, i, x);
    }
    return r;
}

static PyObject *tt_py_json_members(const tt_json *n, int64_t tuples) {
    PyObject *r = PyDict_New();
    for (int64_t i = 0; r && i < n->len; i++) {
        tt_json name = tt_json_name(n, i), item = tt_json_at(n, i);
        bool loc = tuples == 3 && tt_json_named_as(&name, "loc", 3);
        PyObject *k = tt_py_json_text(&name), *x = k ? tt_py_json_of(&item, loc ? 2 : 0) : NULL;
        if (!x || PyDict_SetItem(r, k, x) < 0) Py_CLEAR(r);
        Py_XDECREF(k);
        Py_XDECREF(x);
    }
    return r;
}

static PyObject *tt_py_json_of(const tt_json *n, int64_t tuples) {
    if (n->kind == TT_JSON_NULL) return Py_NewRef(Py_None);
    if (n->kind == TT_JSON_BOOL) return PyBool_FromLong(n->b);
    if (n->kind == TT_JSON_INT || n->kind == TT_JSON_FLOAT) return tt_py_json_number(n);
    if (n->kind == TT_JSON_STR) return tt_py_json_text(n);
    if (Py_EnterRecursiveCall(" while writing a JSON value")) return NULL;
    PyObject *r = n->kind == TT_JSON_LIST ? tt_py_json_items(n, tuples) : tt_py_json_members(n, tuples);
    Py_LeaveRecursiveCall();
    return r;
}

static PyObject *tt_py_twin_of_C_JsonValue(tt_C_JsonValue *v, PyObject *cls) {
    (void)cls;
    tt_json n = tt_any_seen(&v->f_tree);
    if (!v->f_objects) return tt_py_json_of(&n, v->f_tuples);
    PyErr_SetString(PyExc_TypeError, "an object of the module inside an `Any` cannot be given to Python");
    return NULL;
}
