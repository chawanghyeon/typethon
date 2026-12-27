static int tt_heard_hits[TT_LAST_SIGNAL + 1];
static tt_syncobj *tt_heard[TT_LAST_SIGNAL + 1];
static struct sigaction tt_heard_before[TT_LAST_SIGNAL + 1];

static void tt_on_heard(int sig) {
    int saved = errno;
    __atomic_fetch_add(&tt_heard_hits[sig], 1, __ATOMIC_RELAXED);
    tt_wake_poke(&tt_wake);
    errno = saved;
}

static bool tt_heard_waits(int64_t sig) { return __atomic_load_n(&tt_heard_hits[sig], __ATOMIC_RELAXED) > 0; }

static void tt_heard_leave(int64_t sig) {
    tt_syncobj *home = tt_heard[sig];
    tt_heard[sig] = NULL;
    tt_sync_rouse(home, 0);
    tt_sync_release(home);
}

static void tt_heard_restore(int64_t sig) {
    sigaction((int)sig, &tt_heard_before[sig], NULL);
    __atomic_store_n(&tt_heard_hits[sig], 0, __ATOMIC_RELAXED);
    tt_heard_leave(sig);
}

static void tt_heard_wake(int64_t sig) {
    if (tt_heard_waits(sig)) tt_sync_rouse(tt_heard[sig], 0);
}

static void tt_heard_each(void (*act)(int64_t)) {
    for (int64_t sig = 1; sig <= TT_LAST_SIGNAL; sig++) {
        if (tt_heard[sig]) act(sig);
    }
}

static void tt_heard_turn(void) { tt_heard_each(tt_heard_wake); }

static void tt_heard_close(void) { tt_heard_each(tt_heard_restore); }

static bool tt_heard_known(int64_t sig, int line) {
    char said[64];
    if (sig >= 1 && sig <= TT_LAST_SIGNAL) return true;
    snprintf(said, sizeof said, "invalid signal number %lld", (long long)sig);
    tt_raise(TT_VALUE_ERROR, said, line);
    return false;
}

static void tt_heard_add(tt_sync *h, int line) {
    int64_t sig = h->obj->slots[0];
    char said[64];
    struct sigaction hears = {.sa_handler = tt_on_heard, .sa_flags = SA_RESTART}, before;
    if (!tt_heard_known(sig, line)) return;
    if (!tt_loop_active) {
        tt_raise(TT_RUNTIME_ERROR, "no running event loop", line);
        return;
    }
    sigemptyset(&hears.sa_mask);
    if (sigaction((int)sig, &hears, &before) != 0) {
        snprintf(said, sizeof said, "sig %d cannot be caught", (int)sig);
        tt_raise(TT_RUNTIME_ERROR, said, line);
        return;
    }
    if (tt_heard[sig]) tt_heard_leave(sig);
    else tt_heard_before[sig] = before;
    tt_heard[sig] = h->obj;
    h->obj->refs++;
    tt_signal_turn = tt_heard_turn;
    tt_signal_close = tt_heard_close;
}

static bool tt_heard_open(tt_sync *h, int line) { return tt_heard[h->obj->slots[0]] == h->obj; }

static bool tt_heard_take(tt_sync *h, int line) {
    int64_t sig = h->obj->slots[0];
    if (!tt_heard_waits(sig)) return false;
    __atomic_fetch_sub(&tt_heard_hits[sig], 1, __ATOMIC_RELAXED);
    return true;
}

static bool tt_heard_remove(int64_t sig, int line) {
    if (!tt_heard_known(sig, line) || !tt_heard[sig]) return false;
    tt_heard_restore(sig);
    return true;
}

static double tt_heard_clock(int line) {
    int64_t since = tt_loop_now();
    return (double)(tt_clock_base + since) / 1e9;
}
