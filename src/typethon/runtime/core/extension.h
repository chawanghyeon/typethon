typedef struct {
    PyObject_HEAD
    Py_ssize_t borrows;
    PyObject *weak;
} tt_py_object;

static bool tt_py_comes(const void *borrows, int deep);

static bool tt_py_returns(unsigned long thread, int deep) {
    TT_EACH_MARK(m) {
        if (m->thread != thread || m->what == TT_HOLDS || m->what == TT_LENT) continue;
        return m->what == TT_AWAY || tt_py_comes(m->at, deep + 1);
    }
    return false;
}

static bool tt_py_comes(const void *borrows, int deep) {
    bool held = false;
    TT_EACH_MARK(m) {
        if (m->what != TT_HOLDS || m->at != borrows) continue;
        if (m->thread == tt_me() || deep > TT_PY_LINKS || !tt_py_returns(m->thread, deep)) return false;
        held = true;
    }
    return held;
}

static bool tt_py_claimable(const Py_ssize_t *borrows, bool exclusive) {
    return exclusive ? *borrows == 0 : *borrows >= 0;
}

static void tt_py_pause(const void *borrows) {
    tt_wait away = tt_wait_begin(borrows);
    nanosleep(&(struct timespec){0, 1000000}, NULL);
    tt_wait_end(away);
}

static bool tt_py_soon(const void *borrows, bool exclusive) {
    if (!tt_py_comes(borrows, 0)) {
        PyErr_SetString(PyExc_RuntimeError, exclusive ? "Already borrowed" : "Already mutably borrowed");
        return false;
    }
    tt_py_pause(borrows);
    return PyErr_CheckSignals() == 0;
}

static bool tt_py_claim(Py_ssize_t *borrows, bool exclusive) {
    while (!tt_py_claimable(borrows, exclusive))
        if (!tt_py_soon(borrows, exclusive)) return false;
    *borrows = exclusive ? -1 : *borrows + 1;
    return true;
}

static void tt_py_unclaim(Py_ssize_t *borrows) { *borrows = *borrows < 0 ? 0 : *borrows - 1; }

static bool tt_py_borrow(tt_py_object *o, bool exclusive) {
    bool ok = tt_py_claim(&o->borrows, exclusive);
    if (ok) tt_mark_add(TT_HOLDS, &o->borrows);
    return ok;
}

static void tt_py_rested(tt_py_object *o) { tt_mark_end(TT_HOLDS, &o->borrows); }

static void tt_py_lapse(tt_py_object *o) { tt_py_unclaim(&o->borrows); }

static void tt_py_release(tt_py_object *o) {
    if (!o) return;
    tt_py_rested(o);
    tt_py_lapse(o);
}

typedef struct {
    Py_ssize_t *borrows;
    bool exclusive;
    int word;
    uint64_t bit;
} tt_py_use;

static Py_ssize_t *tt_py_lendable;

static int tt_py_place(int word, uint64_t bits) { return word * 64 + __builtin_ctzll(bits); }

static Py_ssize_t tt_py_whole;

static bool tt_py_is_whole(const tt_py_use *uses, int n) { return n > 0 && uses->borrows == &tt_py_whole; }

static void tt_py_rest(const tt_py_use *uses, int n) {
    if (tt_py_is_whole(uses, n)) tt_in_library = false;
    while (n-- > 0) {
        tt_mark_end(TT_HOLDS, uses[n].borrows);
        tt_py_taken.of[uses[n].word] &= ~uses[n].bit;
    }
}

static void tt_py_lapse_uses(const tt_py_use *uses, int n) {
    while (n-- > 0) tt_py_unclaim(uses[n].borrows);
}

static void tt_py_give(const tt_py_use *uses, int n) {
    tt_py_rest(uses, n);
    tt_py_lapse_uses(uses, n);
}

static bool tt_py_take(const tt_py_use *uses, int n) {
    for (int k = 0; k < n; k++) {
        if (tt_py_claimable(uses[k].borrows, uses[k].exclusive)) continue;
        if (!tt_py_soon(uses[k].borrows, uses[k].exclusive)) return false;
        k = -1;
    }
    for (int k = 0; k < n; k++) {
        tt_py_claim(uses[k].borrows, uses[k].exclusive);
        tt_mark_add(TT_HOLDS, uses[k].borrows);
        if (uses[k].bit) tt_py_lendable = uses[k].borrows - tt_py_place(uses[k].word, uses[k].bit);
        tt_py_taken.of[uses[k].word] |= uses[k].bit;
    }
    if (tt_py_is_whole(uses, n)) tt_in_library = true;
    return true;
}

static bool tt_py_keep(const tt_py_use *uses, int n) {
    TT_EACH_MARK(m) {
        for (int k = 0; m->what == TT_LENT && k < n; k++) {
            if (m->at != uses[k].borrows) continue;
            PyErr_SetString(PyExc_RuntimeError, "Already borrowed");
            return false;
        }
    }
    return tt_py_take(uses, n);
}

static bool tt_py_enter(Py_ssize_t *entered) { return tt_py_take(&(tt_py_use){entered, true, 0, 0}, 1); }

static void tt_py_leave(Py_ssize_t *entered) { tt_py_give(&(tt_py_use){entered, true, 0, 0}, 1); }

static Py_ssize_t *tt_py_nth(int word, uint64_t left) { return tt_py_lendable + tt_py_place(word, left); }

#define TT_EACH_LENT(kept, w, left)         \
    for (int w = 0; w < TT_PY_WORDS; w++)   \
        for (uint64_t left = (kept)->taken.of[w] & (kept)->lends.of[w]; left; left &= left - 1)

static tt_py_bits tt_py_hand_out(const tt_call *kept) {
    tt_py_bits alone = {0};
    TT_EACH_LENT(kept, w, left) {
        Py_ssize_t *flag = tt_py_nth(w, left);
        if (*flag < 0) alone.of[w] |= left & -left;
        tt_mark_end(TT_HOLDS, flag);
        tt_mark_add(TT_LENT, flag);
        tt_py_unclaim(flag);
    }
    return alone;
}

static void tt_py_hand_back(const tt_call *kept, tt_py_bits alone) {
    TT_EACH_LENT(kept, w, left) {
        bool exclusive = alone.of[w] & left & -left;
        Py_ssize_t *flag = tt_py_nth(w, left);
        while (!tt_py_claimable(flag, exclusive)) tt_py_pause(flag);
        tt_py_claim(flag, exclusive);
        tt_mark_end(TT_LENT, flag);
        tt_mark_add(TT_HOLDS, flag);
    }
}

static void tt_py_memory(void *o) {
    if (PyObject_IS_GC((PyObject *)o)) PyObject_GC_Del(o);
    else PyObject_Free(o);
}

static bool tt_py_ours(PyObject *o) { return Py_TYPE(o)->tp_free == tt_py_memory; }

static bool tt_py_ready(PyObject *const *given, const char *needs, const tt_py_use *uses, int n) {
    for (;;) {
        const Py_ssize_t *busy = NULL;
        bool exclusive = false;
        for (int k = 0; !busy && needs[k]; k++) {
            if (needs[k] == '-' || !given[k] || !tt_py_ours(given[k])) continue;
            const Py_ssize_t *borrows = &((tt_py_object *)given[k])->borrows;
            exclusive = needs[k] == 'x';
            if (!tt_py_claimable(borrows, exclusive)) busy = borrows;
        }
        for (int k = 0; !busy && k < n; k++) {
            exclusive = uses[k].exclusive;
            if (!tt_py_claimable(uses[k].borrows, exclusive)) busy = uses[k].borrows;
        }
        if (!busy || !tt_py_comes(busy, 0)) return true;
        if (!tt_py_soon(busy, exclusive)) return false;
    }
}

static tt_py_object *tt_py_lend(const tt_py_at *at, PyObject *o, PyTypeObject *type, const char *name, bool exclusive) {
    if (!Py_IS_TYPE(o, type)) {
        tt_py_wrong(at, name, o);
        return NULL;
    }
    return tt_py_apart(at, o) && tt_py_borrow((tt_py_object *)o, exclusive) ? (tt_py_object *)o : NULL;
}

static bool tt_py_watch(PyObject *held, PyObject *o, bool deep) {
    bool ours = tt_py_ours(o), holds = PyList_Check(o) || PyTuple_Check(o) || PyDict_Check(o);
    if (!ours && !holds && !PyAnySet_Check(o) && !PyByteArray_Check(o)) return true;
    if (ours && !tt_py_borrow((tt_py_object *)o, false)) return false;
    PyObject *items = ours ? Py_NewRef(Py_None) : tt_py_items_of(o), *pair = items ? PyTuple_Pack(2, o, items) : NULL;
    bool ok = pair && PyList_Append(held, pair) == 0;
    Py_XDECREF(pair);
    if (ours && !ok) tt_py_release((tt_py_object *)o);
    bool within = ok && deep && holds;
    if (within) ok = Py_EnterRecursiveCall(" while reading an argument") == 0;
    if (within && ok) {
        for (Py_ssize_t i = 0; ok && i < PyTuple_GET_SIZE(items); i++)
            ok = tt_py_watch(held, PyTuple_GET_ITEM(items, i), true);
        Py_LeaveRecursiveCall();
    }
    Py_XDECREF(items);
    return ok;
}

static void tt_py_loosen(PyObject *held, void (*loosen)(tt_py_object *o)) {
    tt_py_walk w = held ? tt_py_walk_of(held) : (tt_py_walk){.failed = true};
    while (tt_py_next_item(&w)) {
        PyObject *o = PyTuple_GET_ITEM(w.item, 0);
        if (tt_py_ours(o)) loosen((tt_py_object *)o);
    }
}

static void tt_py_unwatch(PyObject *held) {
    tt_py_loosen(held, tt_py_release);
    Py_XDECREF(held);
}

static PyObject *tt_py_watched(PyObject *const *given, size_t n, bool deep) {
    PyObject *held = PyList_New(0);
    bool ok = held != NULL;
    for (size_t k = 0; ok && k < n; k++) ok = !given[k] || tt_py_watch(held, given[k], deep);
    if (ok) return held;
    tt_py_unwatch(held);
    return NULL;
}

static bool tt_py_unmoved(PyObject *held) {
    bool same = true;
    tt_py_walk w = tt_py_walk_of(held);
    while (same && tt_py_next_item(&w)) {
        PyObject *o = PyTuple_GET_ITEM(w.item, 0), *now = tt_py_ours(o) ? NULL : tt_py_items_of(o);
        same = tt_py_ours(o) || (now && tt_py_same_items(now, PyTuple_GET_ITEM(w.item, 1)));
        Py_XDECREF(now);
    }
    tt_py_walk_stop(&w);
    return same;
}

static bool tt_py_unread(const tt_py_at *at, PyObject *held) {
    bool same = tt_py_unmoved(held);
    if (!same && !PyErr_Occurred()) tt_py_moved(at, "reads a copy of it");
    return same;
}

static bool tt_py_left_alone(PyObject *callee, PyObject *held) {
    if (!held) return true;
    tt_py_held raised = tt_py_hold();
    bool same = tt_py_unmoved(held);
    tt_py_unwatch(held);
    PyObject *name = same || PyErr_Occurred() ? NULL : tt_py_name_of(callee);
    if (name)
        PyErr_Format(PyExc_RuntimeError, "%U changed what the module gave it, which is a copy; "
                     "return the changed value instead", name);
    Py_XDECREF(name);
    if (same) tt_py_unhold(raised);
    else tt_py_unwritten(raised);
    return same;
}

static struct {
    PyObject *self, *args, *kw;
} tt_py_started;

static void tt_py_forget_started(void) {
    PyObject *args = tt_py_started.args, *kw = tt_py_started.kw;
    tt_py_started.self = tt_py_started.args = tt_py_started.kw = NULL;
    if (args) tt_py_let_go(args);
    if (kw) tt_py_let_go(kw);
}

static PyObject *tt_py_start_with(PyObject *self, PyObject *args, PyObject *kw) {
    tt_py_forget_started();
    if (!self) return NULL;
    tt_py_started.self = self;
    tt_py_started.args = Py_NewRef(args);
    tt_py_started.kw = Py_XNewRef(kw);
    return self;
}

static bool tt_py_starts(PyObject *self, PyObject *args, PyObject *kw) {
    if (tt_py_started.self != self || tt_py_started.args != args || tt_py_started.kw != kw) return false;
    tt_py_forget_started();
    return true;
}

static tt_py_object *tt_py_alloc(PyTypeObject *type, size_t size) {
    if (tt_py_started.self) tt_py_forget_started();
    bool collected = PyType_IS_GC(type);
    tt_py_object *o = collected ? PyObject_GC_New(tt_py_object, type) : (tt_py_object *)PyObject_Malloc(size);
    if (!o) return (tt_py_object *)PyErr_NoMemory();
    if (!collected) PyObject_Init((PyObject *)o, type);
    o->borrows = 0;
    o->weak = NULL;
    return o;
}

static PyObject *tt_py_made(tt_py_object *o) {
    if (PyObject_IS_GC((PyObject *)o)) PyObject_GC_Track(o);
    return (PyObject *)o;
}

#define TT_PY_SEEN_DEEP 1000

typedef struct tt_py_seer tt_py_seer;

typedef struct {
    int (*see)(void *at, tt_py_seer *s);
    void *at;
} tt_py_later;

struct tt_py_seer {
    int (*at)(tt_py_seer *s, void **place, bool needed);
    visitproc visit;
    void *arg;
    int depth;
    tt_py_later *later;
    int64_t len, cap;
};

static bool tt_py_deeper(tt_py_seer *s, int (*see)(void *at, tt_py_seer *s), void *at) {
    if (s->depth < TT_PY_SEEN_DEEP) return ++s->depth;
    if (s->len == s->cap) {
        s->cap = s->cap ? s->cap * 2 : 16;
        s->later = realloc(s->later, (size_t)s->cap * sizeof *s->later);
        if (!s->later) tt_out_of_memory();
    }
    s->later[s->len++] = (tt_py_later){see, at};
    return false;
}

static int tt_py_see_object(PyObject *o, tt_py_seer *s) { return o ? s->visit(o, s->arg) : 0; }

static int tt_py_see_place(tt_py_seer *s, void **place, bool needed) {
    (void)needed;
    return tt_py_see_object((PyObject *)*place, s);
}

static int tt_py_empty_place(tt_py_seer *s, void **place, bool needed) {
    (void)s;
    PyObject *held = (PyObject *)*place;
    if (!held) return 0;
    *place = needed ? Py_NewRef(Py_None) : NULL;
    tt_py_let_go(held);
    return 0;
}

static int tt_py_see_exception(void *at, tt_py_seer *s) {
    tt_exception *e = at;
    if (!tt_py_deeper(s, tt_py_see_exception, e)) return 0;
    if (s->at(s, &e->outside, false) || s->at(s, &e->given, false)) return 1;
    int64_t twice = e->cause == e->context;
    if (e->cause && e->cause->shares == twice && tt_py_see_exception(e->cause, s)) return 1;
    if (e->context && !twice && !e->context->shares && tt_py_see_exception(e->context, s)) return 1;
    for (tt_exception *part = e->parts; part < e->parts + e->parts_len; part++)
        if (tt_py_see_exception(part, s)) return 1;
    s->depth--;
    return 0;
}

static int tt_py_see_all(PyObject *self, tt_py_seer s, int (*reach)(PyObject *, tt_py_seer *)) {
    int stopped = reach(self, &s);
    while (!stopped && s.len) {
        tt_py_later next = s.later[--s.len];
        s.depth = 0;
        stopped = next.see(next.at, &s);
    }
    free(s.later);
    return stopped;
}

static int tt_py_traversed(PyObject *self, visitproc visit, void *arg, int (*reach)(PyObject *, tt_py_seer *)) {
    Py_VISIT(Py_TYPE(self));
    if (((tt_py_object *)self)->borrows < 0) return 0;
    return tt_py_see_all(self, (tt_py_seer){.at = tt_py_see_place, .visit = visit, .arg = arg}, reach);
}

static int tt_py_cleared(PyObject *self, int (*reach)(PyObject *, tt_py_seer *)) {
    tt_py_object *o = (tt_py_object *)self;
    if (o->borrows) return 0;
    o->borrows = -1;
    tt_py_see_all(self, (tt_py_seer){.at = tt_py_empty_place}, reach);
    o->borrows = 0;
    return 0;
}

static bool tt_py_resting(bool running) {
    if (running) PyErr_SetString(PyExc_ValueError, "generator already executing");
    return !running;
}

static bool tt_py_begins(PyObject *given) {
    if (given == Py_None) return true;
    PyErr_SetString(PyExc_TypeError, "can't send non-None value to a just-started generator");
    return false;
}

static PyObject *tt_py_ended(PyObject *made) {
    if (!made && !PyErr_Occurred()) PyErr_SetNone(PyExc_StopIteration);
    return made;
}

static PyObject *tt_py_error_of(PyObject *kind, PyObject *value) {
    if (PyExceptionInstance_Check(kind)) {
        if (value == Py_None) {
            PyErr_Restore(Py_NewRef((PyObject *)Py_TYPE(kind)), Py_NewRef(kind), PyException_GetTraceback(kind));
            return tt_py_fetched();
        }
        PyErr_SetString(PyExc_TypeError, "instance exception may not have a separate value");
        return NULL;
    }
    if (PyExceptionClass_Check(kind)) {
        PyErr_Restore(Py_NewRef(kind), Py_NewRef(value), NULL);
        return tt_py_fetched();
    }
    PyErr_Format(PyExc_TypeError, "exceptions must be classes or instances deriving from BaseException, not %s",
                 Py_TYPE(kind)->tp_name);
    return NULL;
}

static PyObject *tt_py_error_given(PyObject *const *given, Py_ssize_t n) {
    if (n < 1 || n > 3) {
        const char *bound = n < 1 ? "at least 1 argument" : "at most 3 arguments";
        PyErr_Format(PyExc_TypeError, "throw expected %s, got %zd", bound, n);
        return NULL;
    }
#if PY_VERSION_HEX >= 0x030C0000
    if (n > 1 && PyErr_WarnEx(PyExc_DeprecationWarning,
                              "the (type, exc, tb) signature of throw() is deprecated, "
                              "use the single-arg signature instead.",
                              1) < 0) {
        return NULL;
    }
#endif
    PyObject *trace = n > 2 ? given[2] : Py_None;
    if (trace != Py_None && !PyTraceBack_Check(trace)) {
        PyErr_SetString(PyExc_TypeError, "throw() third argument must be a traceback object");
        return NULL;
    }
    PyObject *value = tt_py_error_of(given[0], n > 1 ? given[1] : Py_None);
    if (value && trace != Py_None) PyException_SetTraceback(value, trace);
    return value;
}

static void tt_py_throw_in(PyObject *value, bool begun) {
    tt_py_pass_value(value);
#if PY_VERSION_HEX < 0x030C0000
    if (!begun && tt_raised.error == TT_STOP_ITERATION) tt_iteration_raised("generator raised StopIteration");
#else
    (void)begun;
#endif
}

static PyObject *tt_py_returned(PyObject *last) {
    if (last && last != Py_None) {
        PyObject *stop = PyObject_CallOneArg(PyExc_StopIteration, last);
        if (stop) PyErr_SetObject(PyExc_StopIteration, stop);
        Py_XDECREF(stop);
    }
    Py_XDECREF(last);
    return NULL;
}

static PyObject *tt_py_shut(PyObject *made) {
    if (made) {
        Py_DECREF(made);
        PyErr_SetString(PyExc_RuntimeError, TT_EXIT_IGNORED);
        return NULL;
    }
    if (!PyErr_Occurred()) return Py_NewRef(Py_None);
    bool returned = PyErr_ExceptionMatches(PyExc_StopIteration);
    if (!returned && !PyErr_ExceptionMatches(PyExc_GeneratorExit)) return NULL;
    PyObject *raised = tt_py_fetched();
    bool given = returned && PY_VERSION_HEX >= 0x030D0000;
    PyObject *value = given ? PyObject_GetAttrString(raised, "value") : Py_NewRef(Py_None);
    Py_DECREF(raised);
    return value;
}

static void tt_py_free(PyObject *o) {
    PyTypeObject *type = Py_TYPE(o);
    tt_py_memory(o);
    Py_DECREF(type);
}

static void tt_py_unseen(PyObject *o) {
    if (PyObject_IS_GC(o)) PyObject_GC_UnTrack(o);
    if (!((tt_py_object *)o)->weak) return;
    tt_py_aside kept = tt_py_put_aside();
    PyObject_ClearWeakRefs(o);
    tt_py_take_back(kept);
}

static int tt_py_undeletable(PyObject *value) {
    if (value) return 1;
    PyErr_SetString(PyExc_TypeError, "can't delete attribute");
    return 0;
}

static int tt_py_no_deleter(const char *owner, const char *name) {
    PyErr_Format(PyExc_AttributeError, "property '%s' of '%s' object has no deleter", name, owner);
    return -1;
}

static PyObject *tt_py_render(PyObject *o, void (*show)(PyObject *)) {
    if (!tt_py_borrow((tt_py_object *)o, false)) return NULL;
    tt_text text = {0};
    tt_text *was = tt_capture(&text);
    show(o);
    tt_capture(was);
    tt_py_release((tt_py_object *)o);
    PyObject *s = tt_unwinding ? tt_py_raise() : PyUnicode_DecodeUTF8(text.ptr, (Py_ssize_t)text.len, NULL);
    tt_free(text.ptr);
    return s;
}

static PyObject *tt_py_shown(PyObject *o, const char *type, const char *const *names, PyObject *(*items)(PyObject *)) {
    int within = Py_ReprEnter(o);
    if (within) return within > 0 ? PyUnicode_FromString("...") : NULL;
    PyObject *held = items(o), *text = held ? PyUnicode_FromFormat("%s(", type) : NULL;
    for (Py_ssize_t k = 0; text && k < PyTuple_GET_SIZE(held); k++) {
        PyObject *item = PyTuple_GET_ITEM(held, k);
        PyUnicode_AppendAndDel(&text, PyUnicode_FromFormat("%s%s=%R", k ? ", " : "", names[k], item));
    }
    if (text) PyUnicode_AppendAndDel(&text, PyUnicode_FromString(")"));
    Py_XDECREF(held);
    Py_ReprLeave(o);
    return text;
}

typedef PyObject *(*tt_py_call)(PyObject *self, PyObject *const *args, Py_ssize_t nargs, PyObject *kw);

static PyObject *tt_py_unfit(void) {
    if (!PyErr_ExceptionMatches(PyExc_TypeError)) return NULL;
    PyErr_Clear();
    return Py_NewRef(Py_NotImplemented);
}

static PyObject *tt_py_binary(PyObject *a, PyObject *b, PyTypeObject *type, tt_py_call forward, tt_py_call back) {
    bool first = Py_IS_TYPE(a, type);
    PyObject *self = first ? a : b, *other = first ? b : a;
    tt_py_call call = first ? forward : back;
    return call ? call(self, &other, 1, NULL) : Py_NewRef(Py_NotImplemented);
}

static PyObject *tt_py_power(PyObject *const given[3], PyTypeObject *type, tt_py_call forward, tt_py_call back) {
    if (given[2] == Py_None) return tt_py_binary(given[0], given[1], type, forward, back);
    if (!forward || !Py_IS_TYPE(given[0], type)) return Py_NewRef(Py_NotImplemented);
    return forward(given[0], given + 1, 2, NULL);
}

static Py_ssize_t tt_py_length(PyObject *n) {
    Py_ssize_t size = n ? PyLong_AsSsize_t(n) : -1;
    Py_XDECREF(n);
    if (size < 0 && !PyErr_Occurred()) PyErr_SetString(PyExc_ValueError, "__len__() should return >= 0");
    return size < 0 ? -1 : size;
}

static int tt_py_truth(PyObject *answer) {
    int yes = answer ? answer == Py_True : -1;
    Py_XDECREF(answer);
    return yes;
}

static int tt_py_stored(PyObject *done) {
    Py_XDECREF(done);
    return done ? 0 : -1;
}

static PyObject *tt_py_lacking(const char *method) {
    PyErr_SetString(PyExc_AttributeError, method);
    return NULL;
}

static PyObject *tt_py_item(PyObject *self, Py_ssize_t i) {
    PyObject *index = PyLong_FromSsize_t(i), *item = index ? PyObject_GetItem(self, index) : NULL;
    Py_XDECREF(index);
    return item;
}

static PyObject *tt_py_unequal(PyObject *equal) {
    if (!equal || equal == Py_NotImplemented) return equal;
    PyObject *other = PyBool_FromLong(equal == Py_False);
    Py_DECREF(equal);
    return other;
}

static PyObject *tt_py_as_inherited(PyObject *answer, const char *base, const char *name, PyObject *self, PyObject *other) {
    if (answer != Py_NotImplemented) return answer;
    Py_DECREF(answer);
    PyObject *module = PyImport_ImportModule("collections.abc");
    PyObject *cls = module ? PyObject_GetAttrString(module, base) : NULL;
    PyObject *method = cls ? PyObject_GetAttrString(cls, name) : NULL;
    PyObject *made = method ? PyObject_CallFunctionObjArgs(method, self, other, NULL) : NULL;
    Py_XDECREF(module);
    Py_XDECREF(cls);
    Py_XDECREF(method);
    return made;
}

static Py_hash_t tt_py_identity(PyObject *o) { return PyBaseObject_Type.tp_hash(o); }

static int tt_py_exception(const tt_py_at *at, PyObject *o, tt_exception *out) {
    (void)at;
    tt_call kept = tt_call_aside();
    *out = tt_py_read_part(o);
    tt_unwinding = false;
    tt_call_back(kept);
    return 1;
}

static bool tt_py_leaving(const char *fn, PyObject *const *args, Py_ssize_t nargs, PyObject *kw, PyObject **given,
                          bool reads) {
    if (nargs != 3 || (kw && PyTuple_GET_SIZE(kw))) {
        PyErr_Format(PyExc_TypeError, "%s() takes self and the type, value and traceback of an exception", fn);
        return false;
    }
    if (reads && args[1] != Py_None && !PyExceptionInstance_Check(args[1])) {
        PyErr_Format(PyExc_TypeError, "%s() takes an exception or None, not '%s'", fn, Py_TYPE(args[1])->tp_name);
        return false;
    }
    given[1] = reads ? args[1] : args[0] == Py_None ? Py_False : Py_True;
    return true;
}

static int tt_py_compared(PyObject *a, PyObject *b) {
    if (!Py_IS_TYPE(b, Py_TYPE(a))) return 0;
    if (!tt_py_borrow((tt_py_object *)a, false)) return -1;
    if (tt_py_borrow((tt_py_object *)b, false)) return 1;
    tt_py_release((tt_py_object *)a);
    return -1;
}

static PyObject *tt_py_equal(PyObject *a, PyObject *b, bool eq) {
    tt_py_release((tt_py_object *)a);
    tt_py_release((tt_py_object *)b);
    return tt_unwinding ? tt_py_raise() : PyBool_FromLong(eq);
}

static PyObject *tt_py_forked(PyObject *self, PyObject *unused) {
    (void)self, (void)unused;
    int64_t kept = 0;
    for (int64_t i = 0; i < tt_marks_len; i++) {
        tt_mark m = tt_marks[i];
        Py_ssize_t *borrows = m.what == TT_HOLDS ? (Py_ssize_t *)m.at : NULL;
        if (m.thread == tt_me()) tt_marks[kept++] = m;
        else if (borrows && *borrows > 0) tt_py_unclaim(borrows);
    }
    tt_marks_len = kept;
    Py_RETURN_NONE;
}

static bool tt_py_after_fork(void) {
    static PyMethodDef row = {"after_in_child", tt_py_forked, METH_NOARGS, NULL};
    PyObject *os = PyImport_ImportModule("os"), *call = os ? PyObject_GetAttrString(os, "register_at_fork") : NULL;
    PyObject *given = Py_BuildValue("{s:N}", "after_in_child", PyCFunction_New(&row, NULL)), *none = PyTuple_New(0);
    PyObject *done = call && given && none ? PyObject_Call(call, none, given) : NULL;
    Py_XDECREF(done);
    Py_XDECREF(none);
    Py_XDECREF(given);
    Py_XDECREF(call);
    Py_XDECREF(os);
    return done != NULL;
}

static bool tt_py_only_interpreter(const char *module) {
    static int64_t home = -1;
    int64_t here = PyInterpreterState_GetID(PyInterpreterState_Get());
    if (home < 0) home = here;
    if (home != here) PyErr_Format(PyExc_ImportError, "module %s does not support loading in subinterpreters", module);
    return home == here;
}

static PyTypeObject *tt_py_add_type(PyObject *m, const PyType_Spec *spec, bool exported) {
    PyObject *full = PyUnicode_FromFormat("%s.%s", PyModule_GetName(m), spec->name);
    PyType_Spec named = *spec;
    named.name = full ? PyUnicode_AsUTF8(full) : NULL;
    PyTypeObject *type = named.name ? (PyTypeObject *)PyType_FromSpec(&named) : NULL;
    Py_XDECREF(full);
    if (!type) return NULL;
    type->tp_name = spec->name;
    type->tp_weaklistoffset = offsetof(tt_py_object, weak);
    PyObject *doc = PyObject_GetAttrString((PyObject *)type, "__doc__");
    bool ok = doc && (PyObject_IsTrue(doc) || PyObject_SetAttrString((PyObject *)type, "__doc__", Py_None) == 0);
    Py_XDECREF(doc);
    if (ok && (!exported || PyModule_AddObjectRef(m, spec->name, (PyObject *)type) == 0)) return type;
    Py_DECREF(type);
    return NULL;
}

static PyObject *tt_py_reduced(PyObject *self, bool restored, PyObject *held) {
    PyObject *type = (PyObject *)Py_TYPE(self);
    PyObject *made = !held ? NULL : restored ? PyObject_GetAttrString(type, "_typethon_restore") : Py_NewRef(type);
    if (made) return Py_BuildValue("(NN)", made, held);
    Py_XDECREF(held);
    return NULL;
}

static PyObject *tt_py_uncopied(PyObject *self) {
    PyErr_Format(PyExc_TypeError, "cannot pickle '%s' object", Py_TYPE(self)->tp_name);
    return NULL;
}

typedef struct {
    PyObject_HEAD
    PyObject *field, *given;
} tt_py_default;

static PyObject *tt_py_default_get(PyObject *self, PyObject *o, PyObject *type) {
    tt_py_default *d = (tt_py_default *)self;
    if (o) return Py_TYPE(d->field)->tp_descr_get(d->field, o, type);
    if (d->given) return Py_NewRef(d->given);
    return PyErr_Format(PyExc_AttributeError, "type object '%.100s' has no attribute '%U'",
                        ((PyTypeObject *)type)->tp_name, PyDescr_NAME(d->field));
}

static int tt_py_default_set(PyObject *self, PyObject *o, PyObject *value) {
    PyObject *field = ((tt_py_default *)self)->field;
    return Py_TYPE(field)->tp_descr_set(field, o, value);
}

static void tt_py_default_free(PyObject *self) {
    PyTypeObject *kind = Py_TYPE(self);
    Py_DECREF(((tt_py_default *)self)->field);
    Py_XDECREF(((tt_py_default *)self)->given);
    PyObject_Free(self);
    Py_DECREF(kind);
}

static bool tt_py_put_default(PyObject *type, PyObject *name, PyObject *given) {
    static PyObject *kind;
    static PyType_Slot slots[] = {{Py_tp_descr_get, (void *)tt_py_default_get},
                                  {Py_tp_descr_set, (void *)tt_py_default_set},
                                  {Py_tp_dealloc, (void *)tt_py_default_free},
                                  {0, NULL}};
    static PyType_Spec spec = {"typethon.field", sizeof(tt_py_default), 0,
                               Py_TPFLAGS_DEFAULT | Py_TPFLAGS_DISALLOW_INSTANTIATION, slots};
    PyObject *field = PyDict_GetItemWithError(((PyTypeObject *)type)->tp_dict, name);
    if (!field) return !PyErr_Occurred();
    if (!kind) kind = PyType_FromSpec(&spec);
    tt_py_default *d = kind ? PyObject_New(tt_py_default, (PyTypeObject *)kind) : NULL;
    if (!d) return false;
    d->field = Py_NewRef(field);
    d->given = Py_XNewRef(given);
    bool ok = PyObject_SetAttr(type, name, (PyObject *)d) == 0;
    Py_DECREF(d);
    return ok;
}

static bool tt_py_put_defaults(PyObject *from, PyObject *type) {
    PyObject *fields = PyObject_GetAttrString(from, "__dataclass_fields__");
    tt_py_walk w = fields ? tt_py_walk_of(fields) : (tt_py_walk){.failed = true};
    bool ok = fields != NULL;
    while (ok && tt_py_next_pair(&w)) {
        PyObject *given = PyDict_GetItemWithError(((PyTypeObject *)from)->tp_dict, w.key);
        ok = !PyErr_Occurred() && tt_py_put_default(type, w.key, given);
    }
    tt_py_walk_stop(&w);
    Py_XDECREF(fields);
    return ok;
}

static const char *const tt_py_described[] = {"__dataclass_fields__", "__dataclass_params__", "__match_args__",
                                              "__annotations__",      "__doc__",              "__replace__"};

static bool tt_py_copy_description(PyObject *from, PyObject *type) {
    bool written = PyDict_GetItemString(((PyTypeObject *)type)->tp_dict, "__replace__") != NULL;
    size_t n = sizeof tt_py_described / sizeof *tt_py_described - written;
    for (size_t k = 0; k < n; k++) {
        PyObject *v = PyObject_GetAttrString(from, tt_py_described[k]);
        if (!v && !PyErr_ExceptionMatches(PyExc_AttributeError)) return false;
        PyErr_Clear();
        int bad = v && PyObject_SetAttrString(type, tt_py_described[k], v) < 0;
        Py_XDECREF(v);
        if (bad) return false;
    }
    return tt_py_put_defaults(from, type);
}

static void tt_py_unregister(PyObject *modules, PyObject *name) {
    tt_py_held raised = tt_py_hold();
    if (PyDict_DelItem(modules, name) < 0) PyErr_Clear();
    tt_py_unhold(raised);
}

typedef struct {
    const char *name;
    PyObject *held;
} tt_py_known;

static bool tt_py_globals(PyObject *globals, PyObject *name, const tt_py_known *known) {
    bool ok = globals && name && PyDict_SetItemString(globals, "__builtins__", PyEval_GetBuiltins()) == 0 &&
              PyDict_SetItemString(globals, "__name__", name) == 0;
    for (; ok && known && known->name; known++) ok = PyDict_SetItemString(globals, known->name, known->held) == 0;
    return ok;
}

static bool tt_py_put_names(PyObject *m, const char *source) {
    PyObject *read = PyDict_New(), *name = PyModule_GetNameObject(m), *done = NULL;
    bool ok = tt_py_globals(read, name, NULL) && (done = PyRun_String(source, Py_file_input, read, read));
    ok = ok && PyDict_DelItemString(read, "__builtins__") == 0 && PyDict_Merge(PyModule_GetDict(m), read, 0) == 0;
    Py_XDECREF(done);
    Py_XDECREF(name);
    Py_XDECREF(read);
    return ok;
}

static PyObject *tt_py_record(PyObject *cls, PyObject *items) {
    PyObject *r = PyObject_CallObject(cls, items);
    Py_DECREF(items);
    return r;
}

static PyObject *tt_py_read(PyObject *cls, tt_str text) {
    PyObject *made = PyObject_CallFunction(cls, "s#", text.ptr, (Py_ssize_t)text.len);
    tt_drop_str(&text);
    return made;
}

static bool tt_py_records(PyObject *m, const tt_py_known *known, const char *source, const char *const *names,
                          PyObject **out[], const int *public, size_t n) {
    PyObject *globals = PyDict_New(), *name = PyModule_GetNameObject(m), *done = NULL;
    bool ok = tt_py_globals(globals, name, known) && (done = PyRun_String(source, Py_file_input, globals, globals));
    for (size_t k = 0; ok && k < n; k++) {
        PyObject *cls = PyDict_GetItemString(globals, names[k]);
        ok = cls && ((public && !public[k]) || PyModule_AddObjectRef(m, names[k], cls) == 0);
        if (ok && out) *out[k] = Py_NewRef(cls);
    }
    Py_XDECREF(done);
    Py_XDECREF(name);
    Py_XDECREF(globals);
    return ok;
}

static bool tt_py_class_constants(PyObject *type, const char *source) {
    PyObject *values = PyDict_New(), *globals = PyDict_New(), *name = PyObject_GetAttrString(type, "__name__");
    bool ok = values && globals && PyDict_SetItemString(globals, "__builtins__", PyEval_GetBuiltins()) == 0;
    ok = ok && name && PyDict_SetItem(globals, name, type) == 0;
    PyObject *done = ok ? PyRun_String(source, Py_file_input, globals, values) : NULL;
    Py_XDECREF(name);
    tt_py_walk w = done ? tt_py_walk_of(values) : (tt_py_walk){.failed = true};
    ok = done != NULL;
    while (ok && tt_py_next_pair(&w)) ok = PyObject_SetAttr(type, w.key, w.item) == 0;
    tt_py_walk_stop(&w);
    Py_XDECREF(done);
    Py_XDECREF(globals);
    Py_XDECREF(values);
    return ok;
}

static PyObject *tt_py_managed(PyObject *func, bool gives) {
    static const char source[] =
        "from contextlib import contextmanager\n"
        "from functools import wraps\n"
        "def managed(func, gives):\n"
        "    held = contextmanager(func)\n"
        "    if gives: return held\n"
        "    @contextmanager\n"
        "    @wraps(func)\n"
        "    def entered(*args, **kwargs):\n"
        "        with held(*args, **kwargs): yield\n"
        "    return entered\n";
    static PyObject *managed;
    PyObject *names = managed || !func ? NULL : PyDict_New();
    bool ok = names && PyDict_SetItemString(names, "__builtins__", PyEval_GetBuiltins()) == 0;
    PyObject *done = ok ? PyRun_String(source, Py_file_input, names, names) : NULL;
    if (done) managed = Py_XNewRef(PyDict_GetItemString(names, "managed"));
    Py_XDECREF(done);
    Py_XDECREF(names);
    return managed && func ? PyObject_CallFunction(managed, "OO", func, gives ? Py_True : Py_False) : NULL;
}

static bool tt_py_show_managed(PyObject *m, const char *name, PyObject *func, bool gives) {
    PyObject *made = tt_py_managed(func, gives);
    bool ok = made && PyModule_AddObjectRef(m, name, made) == 0;
    Py_XDECREF(made);
    return ok;
}

static bool tt_py_describe(PyObject *m, const tt_py_known *known, const char *source, PyTypeObject *const *types,
                           size_t n) {
    PyObject *globals = PyDict_New(), *locals = PyDict_New(), *name = PyModule_GetNameObject(m), *done = NULL;
    bool ok = locals && tt_py_globals(globals, name, known);
    PyObject *modules = PyImport_GetModuleDict();
    int present = ok ? PyDict_Contains(modules, name) : -1;
    ok = present == 1 || (present == 0 && PyDict_SetItem(modules, name, m) == 0);
    ok = ok && (done = PyRun_String(source, Py_file_input, globals, locals));
    if (present == 0) tt_py_unregister(modules, name);
    for (size_t k = 0; ok && k < n; k++) {
        PyObject *from = PyDict_GetItemString(locals, types[k]->tp_name);
        ok = from && tt_py_copy_description(from, (PyObject *)types[k]);
    }
    Py_XDECREF(done);
    Py_XDECREF(name);
    Py_XDECREF(locals);
    Py_XDECREF(globals);
    return ok;
}
