static void tt_signal_set(int sig, bool ignored, int line) {
    struct sigaction chosen = {.sa_handler = ignored ? SIG_IGN : SIG_DFL};
    if (sig < 1 || sig > TT_LAST_SIGNAL) {
        tt_raise(TT_VALUE_ERROR, "signal number out of range", line);
        return;
    }
    sigemptyset(&chosen.sa_mask);
    if (sigaction(sig, &chosen, NULL) != 0) tt_raise_os(errno, NULL, line);
    else tt_signals_kept |= UINT64_C(1) << (sig - 1);
}

static void tt_signal_raise(int sig, int line) {
    if (raise(sig) != 0) tt_raise_os(EINVAL, NULL, line);
    else tt_interrupted(line);
}
