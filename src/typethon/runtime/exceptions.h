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
    TT_PYTHON_ERROR,
    TT_USER,
} tt_error;

typedef enum { TT_NO_KEY, TT_INT_KEY, TT_BOOL_KEY, TT_STR_KEY, TT_TUPLE_KEY, TT_NO_ARGS } tt_key_kind;

typedef struct {
    tt_error error;
    int line;
    tt_str text;
    tt_key_kind key;
    int64_t key_int;
    tt_str key_str;
    void *data;
    void (*drop)(void *);
} tt_exception;

static bool tt_unwinding;
static tt_exception tt_raised;

static tt_exception tt_take(void) {
    tt_exception e = tt_raised;
    tt_raised.text = tt_raised.key_str = (tt_str){0};
    tt_raised.data = NULL;
    return e;
}

static void tt_forget_raised(void) {
    if (tt_raised.data) tt_raised.drop(tt_raised.data);
    tt_raised.data = NULL;
}

static void tt_hand_over(tt_exception *e) {
    tt_raised.data = e->data;
    tt_raised.drop = e->drop;
    e->data = NULL;
}

static void tt_drop_exception(tt_exception *e) {
    tt_forget_cursor(e->text.ptr);
    tt_forget_cursor(e->key_str.ptr);
    free(e->text.ptr);
    free(e->key_str.ptr);
    if (e->data) e->drop(e->data);
}

static void tt_keep(tt_str *into, tt_str from, int line) {
    tt_forget_cursor(into->ptr);
    char *text = realloc(into->ptr, (size_t)from.len + 1);
    if (!text) tt_out_of_memory();
    if (from.len) memcpy(text, from.ptr, (size_t)from.len);
    *into = (tt_str){text, from.len, from.chars};
}

static void tt_raise_str(tt_error error, tt_str msg, int line) {
    if (tt_unwinding) return;
    tt_keep(&tt_raised.text, msg, line);
    tt_raised.error = error;
    tt_raised.line = line;
    tt_raised.key = TT_NO_KEY;
    tt_unwinding = true;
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
