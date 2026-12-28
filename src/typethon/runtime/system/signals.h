#ifdef TT_MODULE
static bool tt_py_signal(int sig, const char *choice) {
    PyObject *module = PyImport_ImportModule("signal");
    PyObject *handler = module ? PyObject_GetAttrString(module, choice) : NULL;
    PyObject *before = handler ? PyObject_CallMethod(module, "signal", "iO", sig, handler) : NULL;
    bool set = before != NULL;
    Py_XDECREF(before);
    Py_XDECREF(handler);
    Py_XDECREF(module);
    return set;
}
#endif

static void tt_signal_set(int sig, bool ignored, int line) {
#ifdef TT_MODULE
    (void)line;
    tt_call kept = tt_leave_begin();
    bool set = tt_py_signal(sig, ignored ? "SIG_IGN" : "SIG_DFL");
    tt_leave_end(kept);
    if (!set) tt_py_pass();
#else
    struct sigaction chosen = {.sa_handler = ignored ? SIG_IGN : SIG_DFL};
    if (sig < 1 || sig > TT_LAST_SIGNAL) {
        tt_raise(TT_VALUE_ERROR, "signal number out of range", line);
        return;
    }
    sigemptyset(&chosen.sa_mask);
    if (sigaction(sig, &chosen, NULL) != 0) tt_raise_os(errno, NULL, line);
    else tt_signals_kept |= UINT64_C(1) << (sig - 1);
#endif
}

static void tt_signal_raise(int sig, int line) {
    if (raise(sig) != 0) tt_raise_os(EINVAL, NULL, line);
    else tt_interrupted(line);
}
