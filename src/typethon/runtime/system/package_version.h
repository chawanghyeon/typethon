static PyObject *tt_py_from_utf8(tt_str s);
static PyObject *tt_py_called(PyObject *callee, PyObject **given, size_t n, bool ok);
static void tt_py_pass(void);

static PyObject *tt_py_version(tt_str *name) {
    PyObject *metadata = PyImport_ImportModule("importlib.metadata");
    PyObject *read = metadata ? PyObject_GetAttrString(metadata, "version") : NULL;
    PyObject *given[] = {read ? tt_py_from_utf8(*name) : NULL};
    PyObject *found = tt_py_called(read, given, 1, given[0] != NULL);
    Py_XDECREF(read);
    Py_XDECREF(metadata);
    if (!found || PyUnicode_Check(found)) return found;
    PyErr_Format(PyExc_TypeError, "the metadata of the package has no version, but %.100s", Py_TYPE(found)->tp_name);
    Py_DECREF(found);
    return NULL;
}

static tt_str tt_package_version(tt_str *name, int line) {
    (void)line;
    tt_call kept = tt_call_aside();
    PyObject *found = tt_py_version(name);
    Py_ssize_t size;
    const char *text = found ? PyUnicode_AsUTF8AndSize(found, &size) : NULL;
    tt_str version = text ? tt_str_new(text, (size_t)size) : tt_no_str();
    Py_XDECREF(found);
    tt_call_back(kept);
    if (!text) tt_py_pass();
    return version;
}
