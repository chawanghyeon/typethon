static bool tt_py_is_json(PyObject *o) {
    bool number = PyBool_Check(o) || PyLong_Check(o) || PyFloat_Check(o);
    return o == Py_None || number || PyUnicode_Check(o) || PyList_Check(o) || PyDict_Check(o);
}

static int tt_py_json_put(const tt_py_at *at, PyObject *o, tt_text *out);

static int tt_py_json_int(PyObject *o, tt_text *out) {
    int over = 0;
    long long v = PyLong_AsLongLongAndOverflow(o, &over);
    if (!over) {
        tt_json_put_int(out, v);
        return !(v == -1 && PyErr_Occurred());
    }
    PyObject *shown = PyLong_Type.tp_repr(o);
    if (shown) tt_json_puts(out, PyUnicode_AsUTF8(shown));
    Py_XDECREF(shown);
    return shown != NULL;
}

static int tt_py_json_str(const tt_py_at *at, PyObject *o, tt_text *out) {
    tt_str s;
    if (!tt_py_str(at, o, &s)) return 0;
    tt_json_put_text(out, &s);
    return 1;
}

static int tt_py_json_list(const tt_py_at *at, PyObject *o, tt_text *out) {
    tt_text_put(out, "[", 1);
    for (Py_ssize_t i = 0; i < PyList_GET_SIZE(o); i++) {
        tt_py_at in = {.up = at, .item = i};
        if (i) tt_text_put(out, ",", 1);
        if (!tt_py_json_put(&in, PyList_GET_ITEM(o, i), out)) return 0;
    }
    tt_text_put(out, "]", 1);
    return 1;
}

static int tt_py_json_dict(const tt_py_at *at, PyObject *o, tt_text *out) {
    Py_ssize_t pos = 0;
    PyObject *k, *x;
    tt_text_put(out, "{", 1);
    for (int64_t n = 0; PyDict_Next(o, &pos, &k, &x); n++) {
        tt_py_at key = {.up = at, .step = "key", .key = k}, in = {.up = at, .step = "value of key", .key = k};
        if (n) tt_text_put(out, ",", 1);
        if (!tt_py_json_str(&key, k, out)) return 0;
        tt_text_put(out, ":", 1);
        if (!tt_py_json_put(&in, x, out)) return 0;
    }
    tt_text_put(out, "}", 1);
    return 1;
}

static int tt_py_json_float(PyObject *o, tt_text *out) {
    double v = PyFloat_AS_DOUBLE(o);
    if (isfinite(v)) tt_json_put_float(out, v, true);
    else tt_json_puts(out, tt_json_token(v));
    return 1;
}

static int tt_py_json_put(const tt_py_at *at, PyObject *o, tt_text *out) {
    if (o == Py_None || PyBool_Check(o)) {
        tt_json_puts(out, o == Py_None ? "null" : o == Py_True ? "true" : "false");
        return 1;
    }
    if (PyLong_Check(o)) return tt_py_json_int(o, out);
    if (PyFloat_Check(o)) return tt_py_json_float(o, out);
    if (PyUnicode_Check(o)) return tt_py_json_str(at, o, out);
    if (!PyList_Check(o) && !PyDict_Check(o)) return tt_py_wrong(at, "a JSON value", o);
    if (Py_EnterRecursiveCall(" while reading a JSON value")) return 0;
    int ok = PyList_Check(o) ? tt_py_json_list(at, o, out) : tt_py_json_dict(at, o, out);
    Py_LeaveRecursiveCall();
    return ok;
}

static int tt_py_twin_into_C_JsonValue(const tt_py_at *at, PyObject *o, PyObject *cls, tt_C_JsonValue *out) {
    (void)cls;
    tt_text text = {0};
    int ok = tt_py_json_put(at, o, &text);
    if (ok) *out = (tt_C_JsonValue){.f_text = tt_text_str(&text)};
    else tt_free(text.ptr);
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
        PyObject *x = tt_py_json_of(&n->items[i], tuples == 1 ? 3 : 0);
        if (!x) Py_CLEAR(r);
        else if (tuples == 2) PyTuple_SET_ITEM(r, i, x);
        else PyList_SET_ITEM(r, i, x);
    }
    return r;
}

static PyObject *tt_py_json_members(const tt_json *n, int64_t tuples) {
    PyObject *r = PyDict_New();
    for (int64_t i = 0; r && i < n->len; i++) {
        bool loc = tuples == 3 && n->names[i].len == 3 && memcmp(n->names[i].ptr, "loc", 3) == 0;
        PyObject *k = tt_py_json_text(&n->names[i]), *x = k ? tt_py_json_of(&n->items[i], loc ? 2 : 0) : NULL;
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
    tt_json_doc doc = {0};
    PyObject *r = NULL;
    if (!v->f_objects && tt_json_parse_held(&v->f_text, &doc)) r = tt_py_json_of(doc.root, v->f_tuples);
    else PyErr_SetString(PyExc_TypeError, "an object of the module inside an `Any` cannot be given to Python");
    tt_json_free(&doc);
    return r;
}
