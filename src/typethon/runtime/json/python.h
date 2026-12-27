static tt_JsonTree tt_py_json_constant(tt_str text) {
    tt_JsonTree made = tt_tree_of(&text, 0);
    tt_drop_str(&text);
    return made;
}

static bool tt_py_is_json(PyObject *o) {
    bool number = PyBool_Check(o) || PyLong_Check(o) || PyFloat_Check(o);
    return o == Py_None || number || PyUnicode_Check(o) || PyList_Check(o) || PyTuple_Check(o) || PyDict_Check(o);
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
    bool tuple = PyTuple_Check(o);
    *out = tt_any_room(TT_JSON_LIST, 0);
    tt_py_walk w = tt_py_walk_in(at, o);
    while (tt_py_next_item(&w)) {
        tt_py_at in = {.up = at, .item = w.at - 1};
        tt_JsonTree item = {0};
        int ok = tt_py_json_tree(&in, w.item, &item);
        tt_any_append(out, item);
        if (!ok) tt_py_walk_stop(&w);
    }
    if (w.failed) return 0;
    if (tuple) *out = tt_any_tupled(*out);
    return 1;
}

static int tt_py_json_key(const tt_py_at *at, PyObject *o, tt_JsonTree *out) {
    if (PyBool_Check(o) || o == Py_None) *out = o == Py_None ? (tt_JsonTree){0} : tt_any_bool(o == Py_True);
    else if (PyLong_Check(o)) return tt_py_json_int(o, out);
    else return tt_py_json_str(at, o, out);
    return 1;
}

static int tt_py_json_dict(const tt_py_at *at, PyObject *o, tt_JsonTree *out) {
    tt_py_walk w = tt_py_walk_in(at, o);
    *out = tt_any_room(TT_JSON_OBJECT, 0);
    while (tt_py_next_pair(&w)) {
        tt_py_at key = {.up = at, .step = "key", .key = w.key}, in = {.up = at, .step = "value of key", .key = w.key};
        tt_JsonTree name = {0}, item = {0};
        int ok = tt_py_json_key(&key, w.key, &name) && tt_py_json_tree(&in, w.item, &item);
        if (ok) tt_any_set(out, &name, item);
        else tt_drop_JsonTree(&item);
        const char *kind = PyUnicode_Check(w.key) ? "str" : "int";
        if (ok && out->block->len != w.at) ok = tt_py_unlike(&key, kind, w.key, "equal to another key");
        tt_drop_JsonTree(&name);
        if (!ok) tt_py_walk_stop(&w);
    }
    return !w.failed;
}

static int tt_py_json_tree(const tt_py_at *at, PyObject *o, tt_JsonTree *out) {
    *out = (tt_JsonTree){0};
    if (o == Py_None) return 1;
    bool plain = PyLong_CheckExact(o) || PyFloat_CheckExact(o) || PyBool_Check(o) || PyUnicode_CheckExact(o);
    plain = plain || PyList_CheckExact(o) || PyDict_CheckExact(o) || PyTuple_CheckExact(o);
    if (!plain && tt_py_strict(at)) return tt_py_wrong(at, "a JSON value", o);
    if (PyBool_Check(o)) *out = tt_any_bool(o == Py_True);
    else if (PyFloat_Check(o)) *out = tt_any_float(PyFloat_AS_DOUBLE(o));
    if (PyBool_Check(o) || PyFloat_Check(o)) return 1;
    if (PyLong_Check(o)) return tt_py_json_int(o, out);
    if (PyUnicode_Check(o)) return tt_py_json_str(at, o, out);
    bool items = PyList_Check(o) || PyTuple_Check(o);
    if (!items && !PyDict_Check(o)) return tt_py_wrong(at, "a JSON value", o);
    if (Py_EnterRecursiveCall(" while reading a JSON value")) return 0;
    int ok = items ? tt_py_json_list(at, o, out) : tt_py_json_dict(at, o, out);
    Py_LeaveRecursiveCall();
    return ok;
}

static int tt_py_twin_into_C_JsonValue(const tt_py_at *at, PyObject *o, PyObject *cls, tt_C_JsonValue *out) {
    (void)cls;
    tt_JsonTree made;
    int ok = tt_py_json_tree(at, o, &made);
    if (ok) *out = (tt_C_JsonValue){.f_$tree = made};
    else tt_drop_JsonTree(&made);
    return ok;
}

static PyObject *tt_py_json_of(const tt_json *n);

static PyObject *tt_py_json_text(const tt_json *n) { return PyUnicode_DecodeUTF8(n->ptr, n->len, NULL); }

static PyObject *tt_py_json_number(const tt_json *n) {
    if (n->kind == TT_JSON_FLOAT) return PyFloat_FromDouble(n->f);
    if (!n->big) return PyLong_FromLongLong(n->i);
    PyObject *text = tt_py_json_text(n), *r = text ? PyLong_FromUnicodeObject(text, 10) : NULL;
    Py_XDECREF(text);
    return r;
}

static PyObject *tt_py_json_items(const tt_json *n) {
    PyObject *r = n->tuple ? PyTuple_New(n->len) : PyList_New(n->len);
    for (int64_t i = n->len; r && i-- > 0;) {
        tt_json item = tt_json_at(n, i);
        PyObject *x = tt_py_json_of(&item);
        if (!x) Py_CLEAR(r);
        else if (n->tuple) PyTuple_SET_ITEM(r, i, x);
        else PyList_SET_ITEM(r, i, x);
    }
    return r;
}

static PyObject *tt_py_json_members(const tt_json *n) {
    PyObject *r = PyDict_New();
    for (int64_t i = 0; r && i < n->len; i++) {
        tt_json name = tt_json_name(n, i), item = tt_json_at(n, i);
        PyObject *k = tt_py_json_of(&name), *x = k ? tt_py_json_of(&item) : NULL;
        if (!x || PyDict_SetItem(r, k, x) < 0) Py_CLEAR(r);
        Py_XDECREF(k);
        Py_XDECREF(x);
    }
    return r;
}

static PyObject *tt_py_json_refused(void) {
    PyErr_SetString(PyExc_TypeError, "an object of the module inside an `Any` cannot be given to Python");
    return NULL;
}

static PyObject *tt_py_json_of(const tt_json *n) {
    if (n->kind == TT_JSON_KEPT) return tt_py_json_refused();
    if (n->kind == TT_JSON_NULL) return Py_NewRef(Py_None);
    if (n->kind == TT_JSON_BOOL) return PyBool_FromLong(n->b);
    if (n->kind == TT_JSON_INT || n->kind == TT_JSON_FLOAT) return tt_py_json_number(n);
    if (n->kind == TT_JSON_STR) return tt_py_json_text(n);
    if (Py_EnterRecursiveCall(" while writing a JSON value")) return NULL;
    PyObject *r = n->kind == TT_JSON_LIST ? tt_py_json_items(n) : tt_py_json_members(n);
    Py_LeaveRecursiveCall();
    return r;
}

static PyObject *tt_py_twin_of_C_JsonValue(tt_C_JsonValue *v, PyObject *cls) {
    (void)cls;
    tt_json n = tt_any_seen(&v->f_$tree);
    return v->f_$objects ? tt_py_json_refused() : tt_py_json_of(&n);
}
