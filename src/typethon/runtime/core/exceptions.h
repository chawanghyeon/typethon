#ifndef TT_USER_EXIT
#define TT_USER_EXIT(error) false
#endif
#ifndef TT_USER_QUIT
#define TT_USER_QUIT(error) false
#endif

typedef enum {
    TT_ARITHMETIC_ERROR,
    TT_ASSERTION_ERROR,
    TT_ATTRIBUTE_ERROR,
    TT_BASE_EXCEPTION,
    TT_BROKEN_PIPE_ERROR,
    TT_CONNECTION_ABORTED_ERROR,
    TT_CONNECTION_ERROR,
    TT_CONNECTION_REFUSED_ERROR,
    TT_CONNECTION_RESET_ERROR,
    TT_E_O_F_ERROR,
    TT_CANCELLED_ERROR,
    TT_EXCEPTION,
    TT_FILE_EXISTS_ERROR,
    TT_FILE_NOT_FOUND_ERROR,
    TT_GENERATOR_EXIT,
    TT_IMPORT_ERROR,
    TT_MODULE_NOT_FOUND_ERROR,
    TT_INDEX_ERROR,
    TT_IS_A_DIRECTORY_ERROR,
    TT_KEY_ERROR,
    TT_KEYBOARD_INTERRUPT,
    TT_LOOKUP_ERROR,
    TT_MEMORY_ERROR,
    TT_BUFFER_ERROR,
    TT_NOT_A_DIRECTORY_ERROR,
    TT_NOT_IMPLEMENTED_ERROR,
    TT_O_S_ERROR,
    TT_OVERFLOW_ERROR,
    TT_PERMISSION_ERROR,
    TT_PROCESS_LOOKUP_ERROR,
    TT_BLOCKING_I_O_ERROR,
    TT_RECURSION_ERROR,
    TT_RUNTIME_ERROR,
    TT_STOP_ASYNC_ITERATION,
    TT_STOP_ITERATION,
    TT_SYSTEM_EXIT,
    TT_TIMEOUT_ERROR,
    TT_TYPE_ERROR,
    TT_UNICODE_ERROR,
    TT_UNICODE_DECODE_ERROR,
    TT_UNICODE_ENCODE_ERROR,
    TT_VALUE_ERROR,
    TT_UNSUPPORTED_OPERATION,
    TT_ZERO_DIVISION_ERROR,
    TT_BASE_EXCEPTION_GROUP,
    TT_EXCEPTION_GROUP,
    TT_DECIMAL_EXCEPTION,
    TT_INVALID_OPERATION,
    TT_DIVISION_BY_ZERO,
    TT_OVERFLOW,
    TT_ZONE_INFO_NOT_FOUND_ERROR,
    TT_SYNTAX_ERROR,
    TT_J_S_O_N_DECODE_ERROR,
    TT_WARNING,
    TT_USER_WARNING,
    TT_DEPRECATION_WARNING,
    TT_PENDING_DEPRECATION_WARNING,
    TT_RUNTIME_WARNING,
    TT_SYNTAX_WARNING,
    TT_FUTURE_WARNING,
    TT_IMPORT_WARNING,
    TT_UNICODE_WARNING,
    TT_BYTES_WARNING,
    TT_RESOURCE_WARNING,
    TT_ENCODING_WARNING,
    TT_PYTHON_ERROR,
    TT_USER,
} tt_error;

typedef enum {
    TT_NO_KEY,
    TT_INT_KEY,
    TT_BOOL_KEY,
    TT_STR_KEY,
    TT_TUPLE_KEY,
    TT_ERRNO_KEY,
    TT_PATH_KEY,
    TT_GROUP_KEY,
    TT_NO_ARGS
} tt_key_kind;

#define TT_TRACE_END 16

typedef struct {
    int64_t len;
    int32_t first[TT_TRACE_END], last[TT_TRACE_END];
} tt_trace;

typedef struct tt_exception tt_exception;
struct tt_exception {
    tt_error error;
    int line;
    tt_str text;
    tt_key_kind key;
    int64_t key_int;
    tt_str key_str;
    void *data;
    void (*drop)(void *);
    void *(*clone)(void *);
    tt_str (*shown)(void *);
    tt_exception *cause;
    tt_exception *context;
    bool suppress;
    tt_str *notes;
    int64_t notes_len;
    int64_t handled;
    int64_t serial;
    void *outside;
    void *given;
    tt_exception *parts;
    int64_t parts_len;
    int64_t mark;
    int64_t origin;
    int64_t shares;
    tt_trace trace;
};

static bool tt_unwinding;
static bool tt_copies_objects;
static bool tt_never_made;
static bool tt_rebuilds_sets;
static tt_exception tt_raised;

static void tt_unhandle(int64_t id);

static void tt_unhandled(tt_exception *e) {
    if (e->handled) tt_unhandle(e->handled);
    e->handled = 0;
}

static void tt_keep(tt_str *into, tt_str from, int line) {
    tt_forget_cursor(into->ptr);
    char *text = realloc(into->ptr, (size_t)from.len + 1);
    if (!text) tt_out_of_memory();
    if (from.len) memcpy(text, from.ptr, (size_t)from.len);
    *into = (tt_str){text, from.len, from.chars};
}

static void tt_release_chain(tt_exception *e);

#ifdef TT_MODULE
typedef struct {
    void (*raised)(void);
    PyObject *(*made)(void *key);
} tt_py_key;

static const tt_py_key *tt_py_keys;

static PyObject *tt_py_attribute(const char *module, const char *name, bool load);
static PyObject *tt_py_named_in(const char *source, const char *name);
static void tt_py_let_go(PyObject *o);
static void tt_py_give_key(void (*raised)(void), void *key);
static void tt_py_linked(void *o, tt_exception *link, bool cause);
static void tt_py_noting(void *o, tt_str *note);
static void *tt_outside_kept(void *o) { return Py_XNewRef((PyObject *)o); }
static void tt_outside_left(void *o) {
    if (o) tt_py_let_go((PyObject *)o);
}
static bool tt_py_is_also(const tt_exception *e, tt_error error);
static bool tt_py_repr_outside(PyObject *o);
static PyObject *tt_py_error_type(tt_error code, bool load);
static PyObject *tt_py_chained(tt_exception *e);
static const char *tt_py_strerror(PyObject *o, int number);
static tt_str tt_py_error_name(PyObject *o);
#define TT_ERROR_NAME(e) \
    ((e)->outside ? tt_py_error_name((e)->outside) : tt_str_cstr(tt_exception_class_name((e)->error)))
#define TT_REPR_OUTSIDE(e) ((e)->outside && tt_py_repr_outside((e)->outside))
#define TT_STRERROR(e) tt_py_strerror((e)->outside, (int)(e)->key_int)
#define TT_IS_ALSO(e, error) ((e)->outside && tt_py_is_also(e, error))
#define TT_LINKED(link, cause) (tt_raised.outside ? tt_py_linked(tt_raised.outside, link, cause) : (void)0)
#define TT_NOTING(e, note) ((e)->outside ? tt_py_noting((e)->outside, note) : (void)0)
#else
static void *tt_outside_kept(void *o) { return o; }
static void tt_outside_left(void *o) { (void)o; }
#define TT_ERROR_NAME(e) tt_str_cstr(tt_exception_class_name((e)->error))
#define TT_REPR_OUTSIDE(e) false
#define TT_STRERROR(e) strerror((int)(e)->key_int)
#define TT_IS_ALSO(e, error) false
#define TT_LINKED(link, cause) ((void)0)
#define TT_NOTING(e, note) ((void)0)
#endif

#define TT_DROP_DEPTH 100

typedef struct tt_late {
    struct tt_late *next;
    void (*drop)(void *);
} tt_late;

static tt_late *tt_lates;
static int tt_drop_depth;

static bool tt_drop_later(void *p, size_t size, void (*drop)(void *)) {
    if (tt_drop_depth < TT_DROP_DEPTH) return false;
    tt_late *late = malloc(sizeof *late + size);
    if (!late) return false;
    *late = (tt_late){tt_lates, drop};
    memcpy(late + 1, p, size);
    tt_lates = late;
    return true;
}

static void tt_drop_end(void) {
    while (tt_drop_depth == 1 && tt_lates) {
        tt_late *late = tt_lates;
        tt_lates = late->next;
        late->drop(late + 1);
        free(late);
    }
    tt_drop_depth--;
}

static void tt_drop_exception(tt_exception *e);
static void tt_late_exception(void *e) { tt_drop_exception(e); }

static void tt_drop_exception(tt_exception *e) {
    tt_unhandled(e);
    if (tt_drop_later(e, sizeof *e, tt_late_exception)) return;
    tt_drop_depth++;
    tt_forget_cursor(e->text.ptr);
    tt_forget_cursor(e->key_str.ptr);
    free(e->text.ptr);
    free(e->key_str.ptr);
    if (e->data) e->drop(e->data);
    tt_release_chain(e);
    tt_outside_left(e->outside);
    tt_outside_left(e->given);
    tt_drop_end();
}

static void tt_release_link(tt_exception **link) {
    tt_exception *node = *link;
    *link = NULL;
    if (!node || node->shares-- > 0) return;
    tt_drop_exception(node);
    free(node);
}

static tt_exception *tt_share_link(tt_exception *node) {
    if (node) node->shares++;
    return node;
}

static void tt_release_chain(tt_exception *e) {
    tt_release_link(&e->cause);
    tt_release_link(&e->context);
    for (int64_t i = 0; i < e->notes_len; i++) {
        tt_forget_cursor(e->notes[i].ptr);
        free(e->notes[i].ptr);
    }
    free(e->notes);
    e->notes = NULL;
    e->notes_len = 0;
    e->suppress = false;
    while (e->parts_len) tt_drop_exception(&e->parts[--e->parts_len]);
    free(e->parts);
    e->parts = NULL;
}

static void tt_clone_into(tt_exception *to, const tt_exception *from);

static tt_exception *tt_clone_node(const tt_exception *from) {
    tt_exception *node = malloc(sizeof *node);
    if (!node) tt_out_of_memory();
    tt_clone_into(node, from);
    return node;
}

static void tt_clone_links(tt_exception *to, const tt_exception *from) {
    to->cause = tt_share_link(from->cause);
    to->context = tt_share_link(from->context);
    to->suppress = from->suppress;
    to->notes = NULL;
    to->notes_len = from->notes_len;
    if (from->notes_len) {
        to->notes = calloc((size_t)from->notes_len, sizeof(tt_str));
        if (!to->notes) tt_out_of_memory();
        for (int64_t i = 0; i < from->notes_len; i++) tt_keep(&to->notes[i], from->notes[i], from->line);
    }
}

static void tt_clone_chain(tt_exception *to, const tt_exception *from) {
    tt_clone_links(to, from);
    to->parts = NULL;
    to->parts_len = from->parts_len;
    if (!from->parts_len) return;
    to->parts = malloc((size_t)from->parts_len * sizeof *to->parts);
    if (!to->parts) tt_out_of_memory();
    for (int64_t i = 0; i < from->parts_len; i++) tt_clone_into(&to->parts[i], &from->parts[i]);
}

static void tt_clone_into(tt_exception *to, const tt_exception *from) {
    *to = *from;
    to->text = to->key_str = (tt_str){0};
    tt_keep(&to->text, from->text, from->line);
    if (from->key_str.ptr) tt_keep(&to->key_str, from->key_str, from->line);
    to->data = from->data ? from->clone(from->data) : NULL;
    to->handled = to->shares = 0;
    to->outside = tt_outside_kept(from->outside);
    to->given = tt_outside_kept(from->given);
    bool whole = tt_copies_objects;
    tt_copies_objects = false;
    tt_clone_chain(to, from);
    tt_copies_objects = whole;
}

static tt_exception tt_copy_exception(tt_exception *e) {
    tt_exception copy;
    tt_clone_into(&copy, e);
    return copy;
}

static tt_exception tt_take(void) {
    tt_exception e = tt_raised;
    tt_raised.text = tt_raised.key_str = (tt_str){0};
    tt_raised.data = NULL;
    tt_raised.shown = NULL;
    tt_raised.cause = tt_raised.context = NULL;
    tt_raised.notes = NULL;
    tt_raised.notes_len = 0;
    tt_raised.suppress = false;
    tt_raised.outside = NULL;
    tt_raised.given = NULL;
    tt_raised.parts = NULL;
    tt_raised.parts_len = 0;
    e.handled = 0;
    return e;
}

static void tt_drop_str(tt_str *s);

static void tt_drop_raised(void) {
    tt_exception gone = tt_take();
    tt_unwinding = false;
    tt_drop_exception(&gone);
}

static void tt_settle_text(tt_exception *e) {
    if (!e->shown) return;
    tt_str text = e->shown(e->data);
    if (tt_unwinding) {
        tt_drop_raised();
        text = tt_str_view("<exception str() failed>", 24);
    }
    tt_keep(&e->text, text, e->line);
    e->shown = NULL;
    tt_drop_str(&text);
}

static bool tt_exits(tt_error error) { return error == TT_SYSTEM_EXIT || TT_USER_EXIT(error); }

static void tt_settle_raised(void) {
    if (!tt_unwinding || !tt_raised.shown) return;
    if (tt_exits(tt_raised.error)) {
        tt_raised.shown = NULL;
        return;
    }
    tt_exception e = tt_take();
    tt_unwinding = false;
    tt_settle_text(&e);
    tt_raised = e;
    tt_unwinding = true;
}

static void tt_forget_raised(void) {
    tt_settle_raised();
    if (tt_raised.data) tt_raised.drop(tt_raised.data);
    tt_raised.data = NULL;
    tt_release_chain(&tt_raised);
}

static void tt_keep_note(tt_exception *e, tt_str *note) {
    tt_str *grown = realloc(e->notes, (size_t)(e->notes_len + 1) * sizeof *grown);
    if (!grown) tt_out_of_memory();
    e->notes = grown;
    e->notes[e->notes_len] = (tt_str){0};
    tt_keep(&e->notes[e->notes_len], *note, e->line);
    e->notes_len++;
}

#ifdef TT_TRACK_CONTEXT
typedef struct {
    tt_exception *item;
    int64_t id;
} tt_handled_entry;

static tt_handled_entry *tt_handled;
static int64_t tt_handled_len;
static int64_t tt_handled_cap;
static int64_t tt_handled_serial;
static int64_t tt_exception_serial;
static TT_THREAD const tt_exception *tt_handled_outer;

static void tt_identify(tt_exception *e) {
    if (!e->serial) e->serial = ++tt_exception_serial;
}

static void tt_handled_push(tt_handled_entry entry) {
    if (tt_handled_len == tt_handled_cap) {
        tt_handled_cap = tt_handled_cap ? tt_handled_cap * 2 : 8;
        tt_handled = realloc(tt_handled, (size_t)tt_handled_cap * sizeof *tt_handled);
        if (!tt_handled) tt_out_of_memory();
    }
    tt_handled[tt_handled_len++] = entry;
}

static int64_t tt_handle_begin(tt_exception *e) {
    tt_identify(e);
    tt_handled_push((tt_handled_entry){tt_clone_node(e), ++tt_handled_serial});
    return tt_handled_serial;
}

static void tt_unhandle(int64_t id) {
    for (int64_t i = tt_handled_len; i-- > 0;) {
        if (tt_handled[i].id != id) continue;
        while (tt_handled_len > i) {
            tt_exception *item = tt_handled[--tt_handled_len].item;
            tt_release_link(&item);
        }
        return;
    }
}

static void tt_cut_context(tt_exception *at, int64_t serial) {
    const tt_exception *cut = at->context;
    while (cut && cut->serial != serial) cut = cut->context;
    if (!cut || !serial) return;
    while (at->context != cut) {
        if (at->context->shares) {
            tt_exception *own = tt_clone_node(at->context);
            tt_release_link(&at->context);
            at->context = own;
        }
        at = at->context;
    }
    tt_release_link(&at->context);
}

static void tt_attach_context(void) {
    const tt_exception *handled = tt_handled_len ? tt_handled[tt_handled_len - 1].item : tt_handled_outer;
    if (!handled) return;
    int64_t serial = tt_raised.serial;
    if (serial && handled->serial == serial) return;
    tt_release_link(&tt_raised.context);
    tt_raised.context = tt_clone_node(handled);
    tt_cut_context(tt_raised.context, serial);
    TT_LINKED(tt_raised.context, false);
}

static void tt_note_handled(const tt_exception *e, tt_str *note) {
    void *told = e->outside;
    for (int64_t i = 0; i < tt_handled_len; i++) {
        for (tt_exception *copy = tt_handled[i].item; copy; copy = copy->context) {
            if (copy->serial != e->serial || copy->notes_len >= e->notes_len) continue;
            tt_keep_note(copy, note);
            if (copy->outside && copy->outside != told) TT_NOTING(copy, note);
            told = copy->outside ? copy->outside : told;
        }
    }
}

typedef struct {
    tt_handled_entry *entries;
    int64_t len;
} tt_parked;

static tt_parked tt_park(int64_t base) {
    tt_parked parked = {NULL, tt_handled_len - base};
    if (parked.len <= 0) return (tt_parked){0};
    size_t size = (size_t)parked.len * sizeof *parked.entries;
    parked.entries = malloc(size);
    if (!parked.entries) tt_out_of_memory();
    memcpy(parked.entries, tt_handled + base, size);
    tt_handled_len = base;
    return parked;
}

static void tt_unpark(tt_parked *parked) {
    for (int64_t i = 0; i < parked->len; i++) tt_handled_push(parked->entries[i]);
    free(parked->entries);
    *parked = (tt_parked){0};
}

#define tt_caught(held) ((held)->handled = tt_handle_begin(held))
#define TT_PARKED tt_parked parked;
#define TT_ENTER int64_t tt_base = tt_handled_len; (void)tt_base;
#define TT_PARK(g) (g)->parked = tt_park(tt_base);
#define TT_UNPARK(g) tt_unpark(&(g)->parked);
#else
static void tt_identify(tt_exception *e) { (void)e; }
static void tt_unhandle(int64_t id) { (void)id; }
static void tt_attach_context(void) {}
static void tt_note_handled(const tt_exception *e, tt_str *note) { (void)e, (void)note; }
#define tt_caught(held) ((void)(held))
#define TT_PARKED
#define TT_ENTER
#define TT_PARK(g)
#define TT_UNPARK(g)
#endif

#if defined(TT_TRACK_CONTEXT) && defined(TT_MODULE)
#define TT_GIVEN(how) if ((how) == 2) tt_attach_context();
#else
#define TT_GIVEN(how)
#endif

static void tt_raise_bare(tt_error error, tt_str msg, int line) {
    tt_keep(&tt_raised.text, msg, line);
    tt_raised.error = error;
    tt_raised.line = line;
    tt_raised.key = TT_NO_KEY;
    tt_raised.serial = 0;
    tt_raised.shown = NULL;
    tt_raised.mark = tt_raised.origin = tt_raised.trace.len = 0;
    tt_unwinding = true;
}

__attribute__((cold, noinline)) static void tt_passed(int32_t at) {
    tt_trace *t = &tt_raised.trace;
    if (t->len < TT_TRACE_END) t->first[t->len] = at;
    else t->last[t->len % TT_TRACE_END] = at;
    t->len++;
}

static void tt_blame(int line) {
    if (tt_raised.line <= 0) tt_raised.line = line;
}

static void tt_mend_raised(void) {
    tt_str *text = &tt_raised.text;
    int64_t end = 0;
    const char *why = "";
    if (tt_utf8_broken(text->ptr, text->len, 0, &end, &why) == text->len) return;
    char *mended = malloc((size_t)text->len * 3);
    if (!mended) tt_out_of_memory();
    tt_keep(text, tt_str_view(mended, tt_utf8_mend(mended, text->ptr, text->len)), tt_raised.line);
    free(mended);
}

static void tt_raise_str(tt_error error, tt_str msg, int line) {
    if (tt_unwinding) return;
    tt_raise_bare(error, msg, line);
    tt_mend_raised();
    tt_attach_context();
}

static void tt_reraise(const tt_exception *e) {
    if (tt_unwinding) return;
    tt_raise_bare(e->error, e->text, e->line);
    tt_raised.serial = e->serial;
    tt_raised.outside = tt_outside_kept(e->outside);
    tt_raised.given = tt_outside_kept(e->given);
    tt_raised.key = e->key;
    tt_raised.key_int = e->key_int;
    tt_raised.mark = e->mark;
    tt_raised.origin = e->origin;
    tt_raised.trace = e->trace;
    bool named = e->key == TT_STR_KEY || e->key == TT_PATH_KEY || e->key == TT_GROUP_KEY;
    if (named) tt_keep(&tt_raised.key_str, e->key_str, e->line);
    tt_release_chain(&tt_raised);
    tt_raised.data = e->data ? e->clone(e->data) : NULL;
    tt_raised.drop = e->drop;
    tt_raised.clone = e->clone;
    tt_raised.shown = e->shown;
    tt_clone_chain(&tt_raised, e);
    tt_attach_context();
}

static void tt_chain_from(const tt_exception *cause) {
    tt_release_link(&tt_raised.cause);
    tt_raised.cause = cause ? tt_clone_node(cause) : NULL;
    tt_raised.suppress = true;
    TT_LINKED(tt_raised.cause, true);
}

static void tt_exception_add_note(tt_exception *e, tt_str *note) {
    tt_keep_note(e, note);
    TT_NOTING(e, note);
    tt_note_handled(e, note);
}

static void tt_raise_key(tt_key_kind kind, int64_t k, tt_str text, int line) {
    if (tt_unwinding) return;
    tt_raise_str(TT_KEY_ERROR, text, line);
    tt_raised.key = kind;
    tt_raised.key_int = k;
}

static tt_str tt_ascii_view(const char *p, int64_t n) { return (tt_str){(char *)p, n, n}; }

static const char tt_two_digits[201] =
    "0001020304050607080910111213141516171819202122232425262728293031323334353637383940414243444546474849"
    "5051525354555657585960616263646566676869707172737475767778798081828384858687888990919293949596979899";

static tt_str tt_int_text(char buf[24], int64_t x) {
    int64_t at = 24;
    uint64_t u = x < 0 ? 0 - (uint64_t)x : (uint64_t)x;
    for (; u >= 100; u /= 100) {
        at -= 2;
        memcpy(buf + at, tt_two_digits + 2 * (u % 100), 2);
    }
    if (u >= 10) buf[--at] = (char)('0' + u % 10), u /= 10;
    buf[--at] = (char)('0' + u);
    if (x < 0) buf[--at] = '-';
    TT_KNOWN(at >= 4 && at < 24);
    return tt_ascii_view(buf + at, 24 - at);
}

static tt_str tt_bool_text(bool x) { return x ? tt_ascii_view("True", 4) : tt_ascii_view("False", 5); }

static void tt_key_error_int(int64_t k, int line) {
    char text[24];
    tt_raise_key(TT_INT_KEY, k, tt_int_text(text, k), line);
}

static void tt_key_error_bool(bool k, int line) {
    tt_raise_key(TT_BOOL_KEY, k, tt_bool_text(k), line);
}

#ifdef TT_MODULE
static void tt_give(PyObject *args) {
    void *old = tt_raised.given;
    tt_raised.given = args;
    tt_outside_left(old);
}
#define TT_GIVE(...)                                 \
    do {                                             \
        tt_call tt_kept = tt_call_aside();           \
        PyObject *tt_args = Py_BuildValue(__VA_ARGS__); \
        if (!tt_args) PyErr_Clear();                 \
        tt_call_back(tt_kept);                       \
        tt_give(tt_args);                            \
    } while (0)
#define TT_GIVE_KEY(raised, key) tt_py_give_key((void (*)(void))(raised), key)
#else
#define TT_GIVE(...) ((void)0)
#define TT_GIVE_KEY(raised, key) ((void)0)
#endif

static tt_text *tt_capture(tt_text *into) {
    tt_text *was = tt_out_into;
    tt_out_into = into;
    return was;
}

static void tt_raise(tt_error error, const char *msg, int line) {
    tt_raise_str(error, tt_str_view(msg, (int64_t)strlen(msg)), line);
}

static void tt_raise_empty(tt_error error, int line) {
    if (tt_unwinding) return;
    tt_raise(error, "", line);
    tt_raised.key = TT_NO_ARGS;
}

typedef struct {
    bool unwinding;
    tt_exception raised;
} tt_suspended;

static tt_suspended tt_set_aside(tt_error now) {
    tt_suspended kept = {tt_unwinding, tt_raised};
    tt_raised = (tt_exception){.error = now};
    tt_unwinding = true;
    return kept;
}

static tt_suspended tt_close_begin(void) {
    tt_suspended kept = tt_set_aside(TT_GENERATOR_EXIT);
    tt_raised.key = TT_NO_ARGS;
    return kept;
}

static void tt_close_end(tt_suspended kept) {
    tt_drop_raised();
    tt_unwinding = kept.unwinding;
    tt_raised = kept.raised;
}

static void tt_run_at_exit(void (*run)(void)) {
    tt_suspended kept = tt_set_aside(TT_EXCEPTION);
    bool again = true;
    while (again) {
        tt_unwinding = false;
        run();
        again = tt_unwinding;
        if (again) tt_drop_raised();
    }
    tt_close_end(kept);
}

static void tt_iteration_raised(const char *message) {
    tt_exception raised = tt_take();
    tt_unwinding = false;
    tt_raise(TT_RUNTIME_ERROR, message, raised.line);
    tt_chain_from(&raised);
    tt_release_link(&tt_raised.context);
    tt_raised.context = tt_clone_node(&raised);
    tt_drop_exception(&raised);
}

static void tt_throw_passed(const tt_exception *thrown) {
    const tt_exception *cause = tt_raised.cause;
    if (!tt_unwinding || tt_raised.error != TT_RUNTIME_ERROR || thrown->error != TT_STOP_ITERATION) return;
    if (!cause || cause->error != thrown->error || cause->serial != thrown->serial) return;
    tt_drop_raised();
    tt_reraise(thrown);
}

#define TT_EXIT_IGNORED "generator ignored GeneratorExit"

static void tt_exit_ignored(const char *message) {
    if (!tt_unwinding || tt_raised.error != TT_GENERATOR_EXIT || !tt_raised.text.len) return;
    int line = tt_raised.line;
    tt_drop_raised();
    tt_raise(TT_RUNTIME_ERROR, message, line);
}

static void tt_generator_exit_end(const char *ignored) {
    tt_exit_ignored(ignored);
    if (tt_unwinding && tt_raised.error == TT_GENERATOR_EXIT) tt_drop_raised();
}

static void tt_close_given(tt_suspended kept) {
    tt_generator_exit_end(TT_EXIT_IGNORED);
    if (tt_unwinding) {
        tt_drop_exception(&kept.raised);
        return;
    }
    tt_unwinding = true;
    tt_raised = kept.raised;
}

static void tt_exit_number(tt_exception *e, int64_t code) {
    e->key = TT_INT_KEY;
    e->key_int = code;
}

static bool tt_form_is(tt_str form, const char *text) {
    return form.len == (int64_t)strlen(text) && !memcmp(form.ptr, text, (size_t)form.len);
}

static void tt_exit_given(tt_exception *e, tt_str form) {
    if (form.len < 2) return;
    char *end = NULL;
    long long code = strtoll(form.ptr + 1, &end, 10);
    if (end != form.ptr + 1 && *end == ',') tt_exit_number(e, (int64_t)code);
    else if (tt_form_is(form, "(True,)")) tt_exit_number(e, 1);
    else if (tt_form_is(form, "()") || tt_form_is(form, "(None,)")) tt_exit_number(e, 0);
    else if (tt_form_is(form, "(False,)")) tt_exit_number(e, 0);
}

static _Noreturn void tt_system_exit(void) {
    tt_out_flush();
    int code = 0;
    if (tt_raised.key == TT_INT_KEY) code = (int)(tt_raised.key_int & 0xFF);
    if (tt_raised.key == TT_NO_KEY) {
        code = 1;
        tt_err_line(tt_str_view(tt_raised.text.ptr, (int64_t)tt_raised.text.len));
    }
    exit(code);
}

static _Noreturn void tt_interrupt_exit(void) {
    tt_out_flush();
    fprintf(stderr, "KeyboardInterrupt\n");
    fflush(stderr);
    signal(SIGINT, SIG_DFL);
    raise(SIGINT);
    exit(130);
}
