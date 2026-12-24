static int tt_py_twin_into_Decimal(const tt_py_at *at, PyObject *o, PyObject *cls, tt_Decimal *out) {
    PyObject *said = ((PyTypeObject *)cls)->tp_str(o);
    Py_ssize_t n = 0;
    const char *digits = said ? PyUnicode_AsUTF8AndSize(said, &n) : NULL;
    if (digits) {
        tt_str view = tt_str_view(digits, n);
        *out = tt_dec_from_str(&view, 0);
    }
    Py_XDECREF(said);
    if (!digits) return 0;
    if (!tt_unwinding) return 1;
    tt_drop_raised();
    return tt_py_unlike(at, "Decimal", o, "with an exponent typethon cannot hold");
}

static PyObject *tt_py_twin_of_Decimal(tt_Decimal *v, PyObject *cls) { return tt_py_read(cls, tt_dec_str(v)); }
