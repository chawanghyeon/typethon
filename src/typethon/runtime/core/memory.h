#ifdef TT_MODULE
#include <pthread.h>

static _Thread_local char *tt_stack_floor;

static void tt_find_stack_floor(void) {
    if (tt_stack_floor) return;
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

static bool tt_fits_stack(void) { return (char *)__builtin_frame_address(0) > tt_stack_floor; }
#else
static bool tt_fits_stack(void) { return true; }
#endif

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
}

static void *tt_realloc(void *old, size_t n) {
    void *p = n > PTRDIFF_MAX ? NULL : realloc(old, n ? n : 1);
    if (!p) tt_out_of_memory();
    if (!old) TT_COUNT(1);
    return p;
}

static void *tt_alloc(size_t n) { return tt_realloc(NULL, n); }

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

static void tt_text_put(tt_text *t, const char *p, size_t n) {
    if (n == 0) return;
    if (t->len + n > t->cap) {
        t->cap = (size_t)tt_grown((int64_t)t->cap, tt_size((int64_t)t->len, 1, (int64_t)n), 64);
        t->ptr = tt_realloc(t->ptr, t->cap);
    }
    memcpy(t->ptr + t->len, p, n);
    t->len += n;
}

#define TT_MOST_ITEMS ((int64_t)1 << 47)

static bool tt_size_fits(int64_t base, int64_t count, int64_t each, int line) {
    int64_t product, total;
    if (!__builtin_mul_overflow(count, each, &product) && !__builtin_add_overflow(base, product, &total) && total >= 0 &&
        total <= TT_MOST_ITEMS)
        return true;
    tt_raise(TT_MEMORY_ERROR, "out of memory", line);
    return false;
}

static void tt_free(void *p) {
    if (p) TT_COUNT(-1);
    free(p);
}

static void tt_raise_text(tt_error error, tt_text *text, size_t end, int line) {
    tt_raise_str(error, tt_str_view(text->ptr, (int64_t)end), line);
    tt_free(text->ptr);
}

static void tt_raise_shown_key(tt_text *key, tt_text *was, int line) {
    tt_capture(was);
    tt_raise_text(TT_KEY_ERROR, key, key->len, line);
}
