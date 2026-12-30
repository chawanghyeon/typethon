#ifdef TT_MODULE
typedef struct {
    uint64_t of[TT_PY_WORDS];
} tt_py_bits;

typedef struct {
    void *(*out)(void);
    void (*in)(void *kept);
} tt_beside;

static const tt_beside *tt_beside_call;

typedef struct {
    tt_suspended was;
    tt_text *into;
    tt_late *lates;
    void *beside;
    int drop_depth;
    bool copies, inside;
    tt_py_bits taken, lends;
#ifdef TT_TRACK_CONTEXT
    tt_handled_entry *handled;
    int64_t handled_len, handled_cap;
    const tt_exception *outer;
    _PyErr_StackItem *seen;
#endif
} tt_call;

static bool tt_in_library;
static tt_py_bits tt_py_taken;
static tt_py_bits tt_py_lends;

static tt_call tt_state_aside(void) {
    tt_call c = {.was = {tt_unwinding, tt_raised}, .into = tt_capture(NULL), .lates = tt_lates};
    c.beside = tt_beside_call ? tt_beside_call->out() : NULL;
    c.drop_depth = tt_drop_depth;
    c.copies = tt_copies_objects;
    c.inside = tt_in_library;
    c.taken = tt_py_taken;
    c.lends = tt_py_lends;
    tt_py_taken = tt_py_lends = (tt_py_bits){0};
    tt_raised = (tt_exception){0};
    tt_unwinding = tt_copies_objects = tt_in_library = false;
    tt_lates = NULL;
    tt_drop_depth = 0;
#ifdef TT_TRACK_CONTEXT
    c.handled = tt_handled;
    c.handled_len = tt_handled_len;
    c.handled_cap = tt_handled_cap;
    c.outer = tt_handled_outer;
    if (tt_handled_len) tt_handled_outer = tt_handled[tt_handled_len - 1].item;
    tt_handled = NULL;
    tt_handled_len = tt_handled_cap = 0;
    c.seen = NULL;
#endif
    return c;
}

#ifdef TT_TRACK_CONTEXT
static void tt_py_show_handled(tt_call *c);
#endif

static tt_call tt_call_aside(void) {
    tt_call c = tt_state_aside();
#ifdef TT_TRACK_CONTEXT
    if (c.handled_len) tt_py_show_handled(&c);
#endif
    return c;
}

static void tt_call_back(tt_call c) {
#ifdef TT_TRACK_CONTEXT
    if (c.seen) {
        PyThreadState_Get()->exc_info = c.seen->previous_item;
        Py_DECREF(c.seen->exc_value);
        free(c.seen);
    }
#endif
    tt_close_end(c.was);
    tt_capture(c.into);
    tt_lates = c.lates;
    tt_drop_depth = c.drop_depth;
    tt_copies_objects = c.copies;
    tt_in_library = c.inside;
    tt_py_taken = c.taken;
    if (tt_beside_call) tt_beside_call->in(c.beside);
#ifdef TT_TRACK_CONTEXT
    free(tt_handled);
    tt_handled = c.handled;
    tt_handled_len = c.handled_len;
    tt_handled_cap = c.handled_cap;
    tt_handled_outer = c.outer;
#endif
}

enum { TT_HOLDS, TT_WANTS, TT_AWAY, TT_LENT };

typedef struct {
    const void *at;
    unsigned long thread;
    int what;
} tt_mark;

static tt_mark *tt_marks;
static int64_t tt_marks_len;
static int64_t tt_marks_cap;

#define TT_EACH_MARK(m) for (const tt_mark *m = tt_marks; m < tt_marks + tt_marks_len; m++)

static unsigned long tt_me(void) { return PyThread_get_thread_ident(); }

static void tt_mark_add(int what, const void *at) {
    if (tt_marks_len == tt_marks_cap) {
        tt_marks_cap = tt_marks_cap ? tt_marks_cap * 2 : 64;
        tt_marks = realloc(tt_marks, (size_t)tt_marks_cap * sizeof *tt_marks);
        if (!tt_marks) tt_out_of_memory();
    }
    tt_marks[tt_marks_len++] = (tt_mark){at, tt_me(), what};
}

static void tt_mark_end(int what, const void *at) {
    for (int64_t i = tt_marks_len; i-- > 0;) {
        if (tt_marks[i].at != at || tt_marks[i].what != what || tt_marks[i].thread != tt_me()) continue;
        tt_marks[i] = tt_marks[--tt_marks_len];
        return;
    }
}

static tt_call tt_leave_begin(void) {
    tt_mark_add(TT_AWAY, NULL);
    return tt_call_aside();
}

static void tt_leave_end(tt_call kept) {
    tt_call_back(kept);
    tt_mark_end(TT_AWAY, NULL);
}

typedef struct {
    tt_call call;
    PyThreadState *state;
    const void *wants;
} tt_wait;

static tt_wait tt_wait_begin(const void *wants) {
    tt_wait w = {.call = tt_state_aside(), .wants = wants};
    tt_mark_add(wants ? TT_WANTS : TT_AWAY, wants);
    w.state = PyEval_SaveThread();
    return w;
}

static void tt_wait_end(tt_wait w) {
    int why = errno;
    PyEval_RestoreThread(w.state);
    tt_mark_end(w.wants ? TT_WANTS : TT_AWAY, w.wants);
    tt_call_back(w.call);
    errno = why;
}

#define TT_WAITED(call)                      \
    __extension__({                          \
        tt_wait tt_away = tt_wait_begin(NULL); \
        __typeof__(call) tt_came = call;     \
        tt_wait_end(tt_away);                \
        tt_came;                             \
    })

#define TT_PY_RUNNING(...)                                                    \
    __extension__({ tt_mark_add(TT_AWAY, NULL);                               \
        __typeof__(__VA_ARGS__) tt_ran = __VA_ARGS__;                         \
        tt_mark_end(TT_AWAY, NULL);                                           \
        tt_ran;                                                               \
    })

static void tt_py_pass(void);
static PyObject *tt_py_loading;

static bool tt_py_signalled(void) {
    int why = errno;
    tt_call kept = tt_call_aside();
    bool stopped = PyErr_CheckSignals() != 0;
    tt_call_back(kept);
    if (stopped) tt_py_pass();
    errno = why;
    return stopped;
}
#else
#define TT_WAITED(call) (call)
#endif
