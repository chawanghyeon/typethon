typedef enum {
    TT_ARITHMETIC_ERROR,
    TT_ASSERTION_ERROR,
    TT_ATTRIBUTE_ERROR,
    TT_E_O_F_ERROR,
    TT_CANCELLED_ERROR,
    TT_EXCEPTION,
    TT_FILE_EXISTS_ERROR,
    TT_FILE_NOT_FOUND_ERROR,
    TT_GENERATOR_EXIT,
    TT_INDEX_ERROR,
    TT_IS_A_DIRECTORY_ERROR,
    TT_KEY_ERROR,
    TT_LOOKUP_ERROR,
    TT_MEMORY_ERROR,
    TT_NOT_A_DIRECTORY_ERROR,
    TT_NOT_IMPLEMENTED_ERROR,
    TT_O_S_ERROR,
    TT_OVERFLOW_ERROR,
    TT_PERMISSION_ERROR,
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
    TT_ZERO_DIVISION_ERROR,
    TT_DECIMAL_EXCEPTION,
    TT_INVALID_OPERATION,
    TT_DIVISION_BY_ZERO,
    TT_OVERFLOW,
    TT_ZONE_INFO_NOT_FOUND_ERROR,
    TT_PYTHON_ERROR,
    TT_USER,
} tt_error;

typedef enum { TT_NO_KEY, TT_INT_KEY, TT_BOOL_KEY, TT_STR_KEY, TT_TUPLE_KEY, TT_NO_ARGS } tt_key_kind;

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
    tt_exception *cause;
    tt_exception *context;
    bool suppress;
    tt_str *notes;
    int64_t notes_len;
    int64_t handled;
};

static bool tt_unwinding;
static tt_exception tt_raised;

static void tt_unhandle(int64_t id);

static void tt_keep(tt_str *into, tt_str from, int line) {
    tt_forget_cursor(into->ptr);
    char *text = realloc(into->ptr, (size_t)from.len + 1);
    if (!text) tt_out_of_memory();
    if (from.len) memcpy(text, from.ptr, (size_t)from.len);
    *into = (tt_str){text, from.len, from.chars};
}

static void tt_release_chain(tt_exception *e);

static void tt_drop_exception(tt_exception *e) {
    if (e->handled) tt_unhandle(e->handled);
    tt_forget_cursor(e->text.ptr);
    tt_forget_cursor(e->key_str.ptr);
    free(e->text.ptr);
    free(e->key_str.ptr);
    if (e->data) e->drop(e->data);
    tt_release_chain(e);
}

static void tt_release_chain(tt_exception *e) {
    if (e->cause) {
        tt_drop_exception(e->cause);
        free(e->cause);
    }
    if (e->context) {
        tt_drop_exception(e->context);
        free(e->context);
    }
    for (int64_t i = 0; i < e->notes_len; i++) {
        tt_forget_cursor(e->notes[i].ptr);
        free(e->notes[i].ptr);
    }
    free(e->notes);
    e->cause = e->context = NULL;
    e->notes = NULL;
    e->notes_len = 0;
    e->suppress = false;
}

static void tt_clone_into(tt_exception *to, const tt_exception *from);

static tt_exception *tt_clone_node(const tt_exception *from) {
    tt_exception *node = malloc(sizeof *node);
    if (!node) tt_out_of_memory();
    tt_clone_into(node, from);
    return node;
}

static void tt_clone_chain(tt_exception *to, const tt_exception *from) {
    to->cause = from->cause ? tt_clone_node(from->cause) : NULL;
    to->context = from->context ? tt_clone_node(from->context) : NULL;
    to->suppress = from->suppress;
    to->notes = NULL;
    to->notes_len = from->notes_len;
    if (from->notes_len) {
        to->notes = calloc((size_t)from->notes_len, sizeof(tt_str));
        if (!to->notes) tt_out_of_memory();
        for (int64_t i = 0; i < from->notes_len; i++) tt_keep(&to->notes[i], from->notes[i], from->line);
    }
}

static void tt_clone_into(tt_exception *to, const tt_exception *from) {
    *to = *from;
    to->text = to->key_str = (tt_str){0};
    tt_keep(&to->text, from->text, from->line);
    if (from->key_str.ptr) tt_keep(&to->key_str, from->key_str, from->line);
    to->data = from->data ? from->clone(from->data) : NULL;
    to->handled = 0;
    tt_clone_chain(to, from);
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
    tt_raised.cause = tt_raised.context = NULL;
    tt_raised.notes = NULL;
    tt_raised.notes_len = 0;
    tt_raised.suppress = false;
    e.handled = 0;
    return e;
}

static void tt_forget_raised(void) {
    if (tt_raised.data) tt_raised.drop(tt_raised.data);
    tt_raised.data = NULL;
    tt_release_chain(&tt_raised);
}

#ifdef TT_TRACK_CONTEXT
typedef struct {
    tt_exception *item;
    int64_t id;
} tt_handled_entry;

static tt_handled_entry *tt_handled;
static int64_t tt_handled_len, tt_handled_cap, tt_handled_serial;

static int64_t tt_handle(const tt_exception *e) {
    if (tt_handled_len == tt_handled_cap) {
        tt_handled_cap = tt_handled_cap ? tt_handled_cap * 2 : 8;
        tt_handled = realloc(tt_handled, (size_t)tt_handled_cap * sizeof *tt_handled);
        if (!tt_handled) tt_out_of_memory();
    }
    tt_handled[tt_handled_len++] = (tt_handled_entry){tt_clone_node(e), ++tt_handled_serial};
    return tt_handled_serial;
}

static void tt_unhandle(int64_t id) {
    for (int64_t i = tt_handled_len; i-- > 0;) {
        if (tt_handled[i].id != id) continue;
        while (tt_handled_len > i) {
            tt_exception *item = tt_handled[--tt_handled_len].item;
            tt_drop_exception(item);
            free(item);
        }
        return;
    }
}

static void tt_attach_context(void) {
    if (tt_handled_len) tt_raised.context = tt_clone_node(tt_handled[tt_handled_len - 1].item);
}

#define tt_caught(held) ((held)->handled = tt_handle(held))
#else
static void tt_unhandle(int64_t id) { (void)id; }
static void tt_attach_context(void) {}
#define tt_caught(held) ((void)(held))
#endif

static void tt_raise_str(tt_error error, tt_str msg, int line) {
    if (tt_unwinding) return;
    tt_keep(&tt_raised.text, msg, line);
    tt_raised.error = error;
    tt_raised.line = line;
    tt_raised.key = TT_NO_KEY;
    tt_attach_context();
    tt_unwinding = true;
}

static void tt_reraise(const tt_exception *e) {
    if (tt_unwinding) return;
    tt_raise_str(e->error, e->text, e->line);
    tt_raised.key = e->key;
    tt_raised.key_int = e->key_int;
    if (e->key == TT_STR_KEY) tt_keep(&tt_raised.key_str, e->key_str, e->line);
    tt_release_chain(&tt_raised);
    tt_raised.data = e->data ? e->clone(e->data) : NULL;
    tt_raised.drop = e->drop;
    tt_raised.clone = e->clone;
    tt_clone_chain(&tt_raised, e);
}

static void tt_chain_from(const tt_exception *cause) {
    if (tt_raised.cause) {
        tt_drop_exception(tt_raised.cause);
        free(tt_raised.cause);
    }
    tt_raised.cause = cause ? tt_clone_node(cause) : NULL;
    tt_raised.suppress = true;
}

static void tt_exception_add_note(tt_exception *e, tt_str *note) {
    tt_str *grown = realloc(e->notes, (size_t)(e->notes_len + 1) * sizeof *grown);
    if (!grown) tt_out_of_memory();
    e->notes = grown;
    e->notes[e->notes_len] = (tt_str){0};
    tt_keep(&e->notes[e->notes_len], *note, e->line);
    e->notes_len++;
}

static void tt_raise_key(tt_key_kind kind, int64_t k, tt_str text, int line) {
    if (tt_unwinding) return;
    tt_raise_str(TT_KEY_ERROR, text, line);
    tt_raised.key = kind;
    tt_raised.key_int = k;
}

static tt_str tt_ascii_view(const char *p, int64_t n) { return (tt_str){(char *)p, n, n}; }

static tt_str tt_int_text(char buf[24], int64_t x) {
    char *end = buf + 24, *p = end;
    uint64_t u = x < 0 ? 0 - (uint64_t)x : (uint64_t)x;
    do *--p = (char)('0' + u % 10);
    while (u /= 10);
    if (x < 0) *--p = '-';
    return tt_ascii_view(p, end - p);
}

static tt_str tt_bool_text(bool x) { return x ? tt_ascii_view("True", 4) : tt_ascii_view("False", 5); }

static void tt_key_error_int(int64_t k, int line) {
    char text[24];
    tt_raise_key(TT_INT_KEY, k, tt_int_text(text, k), line);
}

static void tt_key_error_bool(bool k, int line) {
    tt_raise_key(TT_BOOL_KEY, k, tt_bool_text(k), line);
}

static tt_text *tt_capture(tt_text *into) {
    tt_text *was = tt_out_into;
    tt_out_into = into;
    return was;
}

static void tt_raise(tt_error error, const char *msg, int line) {
    tt_raise_str(error, tt_str_view(msg, (int64_t)strlen(msg)), line);
}

typedef struct {
    bool unwinding;
    tt_exception raised;
} tt_suspended;

static tt_suspended tt_close_begin(void) {
    tt_suspended kept = {tt_unwinding, tt_raised};
    tt_raised = (tt_exception){.error = TT_GENERATOR_EXIT};
    tt_unwinding = true;
    return kept;
}

static void tt_close_end(tt_suspended kept) {
    tt_unwinding = kept.unwinding;
    tt_raised = kept.raised;
}

static void tt_generator_raised(void) {
    int line = tt_raised.line;
    tt_exception e = tt_take();
    tt_drop_exception(&e);
    tt_unwinding = false;
    tt_raise(TT_RUNTIME_ERROR, "generator raised StopIteration", line);
}

static _Noreturn void tt_system_exit(void) {
    tt_out_flush();
    int code = 0;
    if (tt_raised.key == TT_INT_KEY) code = (int)(tt_raised.key_int & 0xFF);
    if (tt_raised.key == TT_NO_KEY) {
        code = 1;
        fprintf(stderr, "%.*s\n", (int)tt_raised.text.len, tt_raised.text.ptr);
    }
    exit(code);
}

static void tt_report(void) {
    tt_unwinding = false;
    if (tt_raised.error == TT_SYSTEM_EXIT) tt_system_exit();
    tt_panic_str(tt_raised.text, tt_raised.line);
}
