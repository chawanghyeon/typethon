static PyObject *tt_py_twin_of_C__bytearray_bytearray(tt_C__bytearray_bytearray *v, PyObject *cls) {
    (void)cls;
    return PyByteArray_FromStringAndSize(v->f_$data.ptr, (Py_ssize_t)v->f_$data.len);
}

static int tt_py_twin_into_C__bytearray_bytearray(const tt_py_at *at, PyObject *o, PyObject *cls,
                                                  tt_C__bytearray_bytearray *out) {
    (void)cls;
    if (!tt_py_apart(at, o)) return 0;
    out->f_$data = tt_bytes_new(PyByteArray_AS_STRING(o), (int64_t)PyByteArray_GET_SIZE(o));
    return 1;
}

static bool tt_py_fill_C__bytearray_bytearray(PyObject *o, tt_C__bytearray_bytearray *v) {
    if (PyByteArray_Resize(o, (Py_ssize_t)v->f_$data.len) < 0) return false;
    tt_put(PyByteArray_AS_STRING(o), 0, v->f_$data.ptr, v->f_$data.len);
    return true;
}
