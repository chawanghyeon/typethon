static int tt_py_twin_into_UUID(const tt_py_at *at, PyObject *o, PyObject *cls, tt_UUID *out) {
    PyObject *bytes = PyObject_GetAttrString(o, "bytes");
    if (!bytes) return 0;
    bool whole = PyBytes_Check(bytes) && PyBytes_GET_SIZE(bytes) == (Py_ssize_t)sizeof out->b;
    if (whole) memcpy(out->b, PyBytes_AS_STRING(bytes), sizeof out->b);
    Py_DECREF(bytes);
    return whole ? 1 : tt_py_unlike(at, "UUID", o, "without 16 bytes");
}

static PyObject *tt_py_twin_of_UUID(tt_UUID *v, PyObject *cls) { return tt_py_read(cls, tt_uuid_hex(*v)); }
