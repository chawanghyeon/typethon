static bool tt_py_lowest_terms(int64_t top, int64_t bottom) {
    uint64_t a = top < 0 ? 0 - (uint64_t)top : (uint64_t)top, b = (uint64_t)bottom;
    while (b) {
        uint64_t rest = a % b;
        a = b;
        b = rest;
    }
    return bottom > 0 && a == 1;
}

static bool tt_py_whole_part(const tt_py_at *at, PyObject *o, const char *name, int64_t *out) {
    PyObject *part = PyObject_GetAttrString(o, name);
    bool ok = part && tt_py_int(at, part, out);
    Py_XDECREF(part);
    return ok;
}

static int tt_py_twin_into_C__fractions_Fraction(const tt_py_at *at, PyObject *o, PyObject *cls,
                                                 tt_C__fractions_Fraction *out) {
    (void)cls;
    if (!tt_py_whole_part(at, o, "numerator", &out->f_$top)) return 0;
    if (!tt_py_whole_part(at, o, "denominator", &out->f_$bottom)) return 0;
    return tt_py_lowest_terms(out->f_$top, out->f_$bottom) ? 1 : tt_py_unlike(at, "Fraction", o, "not in lowest terms");
}

static PyObject *tt_py_twin_of_C__fractions_Fraction(tt_C__fractions_Fraction *v, PyObject *cls) {
    return PyObject_CallFunction(cls, "LL", (long long)v->f_$top, (long long)v->f_$bottom);
}
