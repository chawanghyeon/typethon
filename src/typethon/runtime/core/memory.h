#ifdef TT_MODULE
#include <pthread.h>

static _Thread_local char *tt_stack_floor = (char *)UINTPTR_MAX;

static void tt_find_stack_floor(void) {
#ifdef __APPLE__
    size_t size = pthread_get_stacksize_np(pthread_self());
    char *low = (char *)pthread_get_stackaddr_np(pthread_self()) - size;
#else
    pthread_attr_t attr;
    void *base;
    size_t size;
    pthread_getattr_np(pthread_self(), &attr);
    pthread_attr_getstack(&attr, &base, &size);
    pthread_attr_destroy(&attr);
    char *low = base;
#endif
    size_t margin = size / 4 < ((size_t)1 << 18) ? size / 4 : (size_t)1 << 18;
    tt_stack_floor = low + margin;
}

static bool tt_fits_stack(void) {
    char *at = __builtin_frame_address(0);
    if (at > tt_stack_floor) return true;
    tt_find_stack_floor();
    return at > tt_stack_floor;
}
#else
static bool tt_fits_stack(void) { return true; }
#endif

static bool tt_too_deep(void) {
    if (tt_fits_stack()) return false;
    tt_raise(TT_RECURSION_ERROR, "maximum recursion depth exceeded", 0);
    return true;
}

static char *tt_stack_top;
static uintptr_t tt_stack_span;
static struct sigaction tt_old_faults[2];
static char tt_fault_stack[1 << 17];

static void tt_on_fault(int sig, siginfo_t *info, void *context) {
    uintptr_t at = (uintptr_t)info->si_addr, top = (uintptr_t)tt_stack_top;
    if (at <= top && top - at <= tt_stack_span) {
        static const char msg[] = "panic: stack overflow, the recursion is too deep\n";
        tt_out_flush();
        tt_write_error(msg, sizeof msg - 1);
        tt_panic_exit();
    }
    (void)context;
    sigaction(sig, &tt_old_faults[sig == SIGBUS], NULL);
}

static void tt_runtime_init(char *stack_top) {
    struct rlimit limit;
    getrlimit(RLIMIT_STACK, &limit);
    tt_stack_top = stack_top;
    tt_stack_span = (limit.rlim_cur == RLIM_INFINITY ? (uintptr_t)1 << 30 : (uintptr_t)limit.rlim_cur) + ((uintptr_t)1 << 20);
    stack_t alt = {.ss_sp = tt_fault_stack, .ss_size = sizeof tt_fault_stack, .ss_flags = 0};
    sigaltstack(&alt, NULL);
    struct sigaction on_fault = {.sa_sigaction = tt_on_fault, .sa_flags = SA_SIGINFO | SA_ONSTACK};
    sigemptyset(&on_fault.sa_mask);
    sigaction(SIGSEGV, &on_fault, &tt_old_faults[0]);
    sigaction(SIGBUS, &on_fault, &tt_old_faults[1]);
    signal(SIGPIPE, SIG_IGN);
}

static volatile sig_atomic_t tt_interrupts;

static void tt_on_interrupt(int sig) {
    if (tt_interrupts) {
        signal(sig, SIG_DFL);
        raise(sig);
    }
    tt_interrupts = 1;
}

static void tt_interrupts_on(void) {
#ifndef TT_MODULE
    struct sigaction taken = {.sa_handler = tt_on_interrupt}, old;
    sigemptyset(&taken.sa_mask);
    sigaction(SIGINT, NULL, &old);
    if (old.sa_handler != SIG_IGN) sigaction(SIGINT, &taken, NULL);
#endif
}

#ifdef TT_MODULE
static bool tt_py_signalled(void);
#endif

static bool tt_interrupted(int line) {
    if (tt_unwinding) return false;
#ifdef TT_MODULE
    (void)line;
    return tt_py_signalled();
#else
    if (!tt_interrupts) return false;
    tt_interrupts = 0;
    tt_raise_empty(TT_KEYBOARD_INTERRUPT, line);
    return true;
#endif
}

#ifdef TT_MODULE
#define TT_COUNTS_TURNS unsigned tt_turns = 0;
#define tt_poll_interrupt(line) (__builtin_expect((++tt_turns & 255) == 0, 0) && tt_interrupted(line))
#else
#define TT_COUNTS_TURNS
#define tt_poll_interrupt(line) (__builtin_expect(tt_interrupts != 0, 0) && tt_interrupted(line))
#endif

static bool tt_no_memory(int line) {
    tt_raise(TT_MEMORY_ERROR, "out of memory", line);
    return false;
}

static inline void *tt_try_alloc(size_t n) {
    void *p = n > PTRDIFF_MAX ? NULL : tt_heap_take(n);
    if (p) TT_COUNT(1);
    return p;
}

static void *tt_try_realloc(void *old, size_t n) {
    if (!old) return tt_try_alloc(n);
    return n > PTRDIFF_MAX ? NULL : tt_heap_retake(old, n);
}

static void *tt_realloc(void *old, size_t n) {
    void *p = tt_try_realloc(old, n);
    if (!p) tt_out_of_memory();
    return p;
}

static inline void *tt_alloc(size_t n) {
    void *p = tt_try_alloc(n);
    if (!p) tt_out_of_memory();
    return p;
}

static int64_t tt_size(int64_t base, int64_t count, int64_t each) {
    int64_t product = 0, total = 0;
    bool overflow = __builtin_mul_overflow(count, each, &product);
    if (overflow || __builtin_add_overflow(base, product, &total) || total < 0) tt_out_of_memory();
    return total;
}

#define TT_SHIFT_MAX 0x7fffffffLL

static int64_t tt_front(int64_t cap) { return (-cap) >> 32; }

static int64_t tt_room(int64_t cap) { return (-cap) & 0xffffffffLL; }

static int64_t tt_fronted(int64_t front, int64_t room) { return -(front * 0x100000000LL + room); }

static int64_t tt_shifted(int64_t cap, int64_t by) {
    return cap < 0 ? tt_fronted(tt_front(cap) + by, tt_room(cap) - by) : tt_fronted(by, cap - by);
}

static bool tt_can_shift(int64_t cap, int64_t len) {
    return cap < 0 ? tt_front(cap) < TT_SHIFT_MAX : len >= 8 && cap <= TT_SHIFT_MAX;
}

static int64_t tt_grown(int64_t cap, int64_t need, int64_t least) {
    int64_t c = cap ? cap : least;
    while (c < need) c = tt_size(0, c, 2);
    return c;
}

__attribute__((noinline)) static void tt_text_grow(tt_text *t, size_t n) {
    t->cap = (size_t)tt_grown((int64_t)t->cap, tt_size((int64_t)t->len, 1, (int64_t)n), 64);
    t->ptr = tt_realloc(t->ptr, t->cap);
}

static inline void tt_text_byte(tt_text *t, char c) {
    if (t->len == t->cap) tt_text_grow(t, 1);
    t->ptr[t->len++] = c;
}

static void tt_text_put(tt_text *t, const char *p, size_t n) {
    if (n == 0) return;
    if (t->len + n > t->cap) tt_text_grow(t, n);
    tt_copy_bytes(t->ptr + t->len, p, n);
    t->len += n;
}

static void tt_text_say(tt_text *t, const char *format, va_list args) {
    va_list again;
    va_copy(again, args);
    size_t n = (size_t)vsnprintf(NULL, 0, format, args);
    tt_text_grow(t, n + 1);
    vsnprintf(t->ptr + t->len, n + 1, format, again);
    va_end(again);
    t->len += n;
}

static bool tt_size_fits(int64_t base, int64_t count, int64_t each, int line) {
    int64_t product, total;
    if (!__builtin_mul_overflow(count, each, &product) && !__builtin_add_overflow(base, product, &total) && total >= 0 &&
        total <= TT_MOST_ITEMS)
        return true;
    return tt_no_memory(line);
}

static bool tt_indent_fits(int64_t indent, int line) { return indent <= 0 || tt_size_fits(0, indent, 1024, line); }

static inline void tt_free(void *p) {
    if (p) TT_COUNT(-1);
    tt_heap_give(p);
}

typedef union {
    int64_t held;
    long double aligned;
} tt_holders;

static void *tt_hold(const void *object, size_t size) {
    tt_holders *block = tt_alloc((size_t)tt_size(sizeof(tt_holders), 1, (int64_t)size));
    block->held = 1;
    memcpy(block + 1, object, size);
    return block + 1;
}

static void *tt_hold_again(void *object) {
    ((tt_holders *)object)[-1].held++;
    return object;
}

static bool tt_let_go(void *object) { return --((tt_holders *)object)[-1].held == 0; }

static void tt_free_held(void *object) { tt_free((tt_holders *)object - 1); }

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

static void tt_raise_text(tt_error error, tt_text *text, size_t end, int line) {
    tt_raise_str(error, tt_str_view(text->ptr, (int64_t)end), line);
    tt_free(text->ptr);
}

static void tt_raise_whole(tt_error error, tt_text *text, int line) { tt_raise_text(error, text, text->len, line); }

static void tt_raise_said(tt_error error, int line, const char *format, ...) {
    tt_text text = {0};
    va_list args;
    va_start(args, format);
    tt_text_say(&text, format, args);
    va_end(args);
    tt_raise_whole(error, &text, line);
}

static bool tt_beyond(int64_t n, int64_t low, int64_t high, tt_error error, const char *below, const char *above,
                      int line) {
    if (n >= low && n <= high) return false;
    tt_raise(error, n < low ? below : above, line);
    return true;
}

static void tt_raise_named(tt_error error, const char *why, tt_str *name, int line) {
    tt_text text = {0};
    tt_text_put(&text, why, strlen(why));
    tt_text_put(&text, name->ptr, (size_t)name->len);
    tt_raise_whole(error, &text, line);
}

static void tt_raise_shown_key(tt_text *key, tt_text *was, int line) {
    tt_capture(was);
    tt_raise_text(TT_KEY_ERROR, key, key->len, line);
    tt_raised.key = TT_TUPLE_KEY;
}
