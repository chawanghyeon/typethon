#ifndef _XOPEN_SOURCE
#define _XOPEN_SOURCE 700
#endif
#include <ctype.h>
#include <errno.h>
#include <math.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <float.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <unistd.h>

typedef struct tt_str {
    char *ptr;
    int64_t len;
    int64_t chars;
} tt_str;

static bool tt_is_continuation(unsigned char c) { return (c & 0xC0) == 0x80; }

static int64_t tt_count_chars(const char *p, int64_t n) {
    int64_t k = 0;
    for (int64_t i = 0; i < n; i++) k += !tt_is_continuation((unsigned char)p[i]);
    return k;
}

static int64_t tt_char_before(tt_str *s, int64_t e, int64_t b) {
    int64_t k = e - 1;
    while (k > b && tt_is_continuation((unsigned char)s->ptr[k])) k--;
    return k;
}

static struct {
    const char *ptr;
    int64_t len, index, byte;
} tt_cursor;

static void tt_forget_cursor(const char *p) {
    if (tt_cursor.ptr == p) tt_cursor.ptr = NULL;
}

static tt_str tt_str_view(const char *p, int64_t n) { return (tt_str){(char *)p, n, tt_count_chars(p, n)}; }

static char tt_out_buf[1 << 16];
static size_t tt_out_start, tt_out_len;

static _Noreturn void tt_panic_exit(void) { _exit(101); }

static void tt_write_error(const char *msg, size_t n) {
    ssize_t written = write(2, msg, n);
    (void)written;
}

static _Noreturn void tt_out_failed(int error) {
    char msg[160];
    int n = snprintf(msg, sizeof msg, "panic: failed writing to stdout: %s\n", strerror(error));
    tt_write_error(msg, (size_t)n);
    tt_panic_exit();
}

static void tt_out_write(int fd) {
    while (tt_out_start < tt_out_len) {
        ssize_t n = write(fd, tt_out_buf + tt_out_start, tt_out_len - tt_out_start);
        if (n > 0) {
            tt_out_start += (size_t)n;
        } else if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) {
            struct pollfd ready = {.fd = fd, .events = POLLOUT};
            poll(&ready, 1, -1);
        } else if (n == 0 || errno != EINTR) {
            tt_out_start = tt_out_len = 0;
            tt_out_failed(n == 0 ? EIO : errno);
        }
    }
    tt_out_start = tt_out_len = 0;
}

static size_t (*tt_out_sink)(const char *p, size_t n);
static void tt_panic(const char *msg, int line);
static _Noreturn void tt_out_of_memory(void);

static void tt_out_flush(void) {
    if (!tt_out_sink) {
        tt_out_write(1);
        return;
    }
    size_t n = tt_out_len;
    if (n == 0) return;
    char *pending = malloc(n);
    tt_out_len = 0;
    if (!pending) tt_out_of_memory();
    memcpy(pending, tt_out_buf, n);
    size_t used = tt_out_sink(pending, n), kept = n - used;
    memmove(tt_out_buf + kept, tt_out_buf, tt_out_len);
    memcpy(tt_out_buf, pending + used, kept);
    tt_out_len += kept;
    free(pending);
}

static _Noreturn void tt_out_of_memory(void) {
    tt_out_flush();
    static const char msg[] = "panic: out of memory\n";
    tt_write_error(msg, sizeof msg - 1);
    tt_panic_exit();
}

static void tt_out_printed(void) {
    if (tt_out_sink) tt_out_flush();
}

typedef struct {
    char *ptr;
    size_t len, cap;
} tt_text;

static tt_text *tt_out_into;
static void tt_text_put(tt_text *t, const char *p, size_t n);

static void tt_out_put(const char *p, size_t n) {
    if (tt_out_into) {
        tt_text_put(tt_out_into, p, n);
        return;
    }
    while (n > 0) {
        if (tt_out_len == sizeof tt_out_buf) tt_out_flush();
        size_t room = sizeof tt_out_buf - tt_out_len, k = n < room ? n : room;
        memcpy(tt_out_buf + tt_out_len, p, k);
        tt_out_len += k;
        p += k;
        n -= k;
    }
}

static void tt_out_char(int c) {
    char b = (char)c;
    tt_out_put(&b, 1);
}

static void tt_out_text(const char *s) { tt_out_put(s, strlen(s)); }

static void tt_out_format(const char *format, ...) {
    char b[64];
    va_list args;
    va_start(args, format);
    int n = vsnprintf(b, sizeof b, format, args);
    va_end(args);
    tt_out_put(b, (size_t)n);
}

#ifdef TT_COUNT_ALLOCS
static int64_t tt_live_blocks = 0;
#define TT_COUNT(n) (tt_live_blocks += (n))
static void tt_check_allocs(void) {
    if (tt_live_blocks != 0) {
        tt_out_flush();
        fprintf(stderr, "typethon: %lld blocks still allocated at exit\n", (long long)tt_live_blocks);
        exit(102);
    }
}
#else
#define TT_COUNT(n) ((void)0)
static void tt_check_allocs(void) {}
#endif

static void tt_panic_str(tt_str msg, int line) {
    tt_out_flush();
    fprintf(stderr, "panic at line %d: %.*s\n", line, (int)msg.len, msg.ptr);
    tt_panic_exit();
}

static void tt_panic(const char *msg, int line) { tt_panic_str(tt_str_view(msg, (int64_t)strlen(msg)), line); }

typedef enum {
    TT_ARITHMETIC_ERROR,
    TT_ASSERTION_ERROR,
    TT_EXCEPTION,
    TT_INDEX_ERROR,
    TT_KEY_ERROR,
    TT_LOOKUP_ERROR,
    TT_MEMORY_ERROR,
    TT_NOT_IMPLEMENTED_ERROR,
    TT_OVERFLOW_ERROR,
    TT_RECURSION_ERROR,
    TT_RUNTIME_ERROR,
    TT_TYPE_ERROR,
    TT_VALUE_ERROR,
    TT_ZERO_DIVISION_ERROR,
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
} tt_exception;

static bool tt_unwinding;
static tt_exception tt_raised;

static tt_exception tt_take(void) {
    tt_exception e = tt_raised;
    tt_raised.text = tt_raised.key_str = (tt_str){0};
    return e;
}

static void tt_drop_exception(tt_exception *e) {
    tt_forget_cursor(e->text.ptr);
    tt_forget_cursor(e->key_str.ptr);
    free(e->text.ptr);
    free(e->key_str.ptr);
}

static void tt_keep(tt_str *into, tt_str from, int line) {
    tt_forget_cursor(into->ptr);
    char *text = realloc(into->ptr, (size_t)from.len + 1);
    if (!text) tt_out_of_memory();
    memcpy(text, from.ptr, (size_t)from.len);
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

static tt_str tt_int_text(char buf[24], int64_t x) { return tt_ascii_view(buf, snprintf(buf, 24, "%lld", (long long)x)); }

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

static void tt_report(void) {
    tt_unwinding = false;
    tt_panic_str(tt_raised.text, tt_raised.line);
}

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
    void *p = realloc(old, n ? n : 1);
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

static bool tt_size_fits(int64_t base, int64_t count, int64_t each, int line) {
    int64_t product, total;
    if (!__builtin_mul_overflow(count, each, &product) && !__builtin_add_overflow(base, product, &total) && total >= 0)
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

static tt_str tt_str_alloc(int64_t n, int64_t chars) { return (tt_str){tt_alloc((size_t)n), n, chars}; }

static int64_t tt_put(char *dst, int64_t at, const char *src, int64_t n) {
    if (n) memcpy(dst + at, src, (size_t)n);
    return at + n;
}

static tt_str tt_literal(int64_t at, int64_t n, int64_t chars) { return (tt_str){(char *)tt_literals + at, n, chars}; }

static bool tt_str_static(tt_str *s) { return (uintptr_t)s->ptr - (uintptr_t)tt_literals < sizeof tt_literals; }

static tt_str tt_str_known(const char *s, int64_t n, int64_t chars) {
    if (n == 0 || (n == 1 && (unsigned char)s[0] < 0x80)) return tt_literal(n ? s[0] : 0, n, n);
    tt_str r = tt_str_alloc(n, chars);
    if (n) memcpy(r.ptr, s, (size_t)n);
    return r;
}

static tt_str tt_str_new(const char *s, int64_t n) { return tt_str_known(s, n, tt_count_chars(s, n)); }

#ifdef TT_COUNT_ALLOCS
static void tt_check_chars(tt_str *s) {
    if (s->chars != tt_count_chars(s->ptr, s->len)) tt_panic("internal error: a string holds a wrong length", 0);
}
#else
static void tt_check_chars(tt_str *s) { (void)s; }
#endif

__attribute__((noinline)) static void tt_drop_str(tt_str *s) {
    tt_check_chars(s);
    if (tt_str_static(s)) return;
    tt_forget_cursor(s->ptr);
    tt_free(s->ptr);
}

static void tt_str_reserve(tt_str *s, int64_t cap) {
    if (!tt_str_static(s)) {
        tt_forget_cursor(s->ptr);
        s->ptr = tt_realloc(s->ptr, (size_t)cap);
        return;
    }
    char *p = tt_alloc((size_t)cap);
    tt_put(p, 0, s->ptr, s->len);
    s->ptr = p;
}

static tt_str tt_copy_str(tt_str *s) { return tt_str_known(s->ptr, s->len, s->chars); }

static void tt_extend_str(tt_str *a, tt_str *b) {
    tt_str_reserve(a, tt_size(a->len, 1, b->len));
    a->len = tt_put(a->ptr, a->len, b->ptr, b->len);
    a->chars += b->chars;
}

static tt_str tt_concat_str(tt_str *a, tt_str *b) {
    tt_str r = tt_str_alloc(tt_size(a->len, 1, b->len), a->chars + b->chars);
    tt_put(r.ptr, tt_put(r.ptr, 0, a->ptr, a->len), b->ptr, b->len);
    return r;
}

static void tt_str_push(tt_str *acc, tt_str *piece) {
    int64_t n = tt_size(acc->len, 1, piece->len);
    if (acc->len == 0 || tt_str_static(acc) || tt_grown(0, acc->len, 16) < n) tt_str_reserve(acc, tt_grown(0, n, 16));
    if (piece->len) memcpy(acc->ptr + acc->len, piece->ptr, (size_t)piece->len);
    acc->len = n;
    acc->chars += piece->chars;
}

static int tt_str_cmp(tt_str *a, tt_str *b) {
    int64_t n = a->len < b->len ? a->len : b->len;
    int c = n > 0 ? memcmp(a->ptr, b->ptr, (size_t)n) : 0;
    if (c) return c;
    return (a->len > b->len) - (a->len < b->len);
}

static int tt_utf8_width(unsigned char c) { return c < 0x80 ? 1 : c < 0xE0 ? 2 : c < 0xF0 ? 3 : 4; }

static bool tt_is_space(uint32_t c);

static int64_t tt_str_len(tt_str *s) {
    tt_check_chars(s);
    return s->chars;
}

static bool tt_str_eq(tt_str *a, tt_str *b) { return a->len == b->len && tt_str_cmp(a, b) == 0; }

static uint64_t tt_mix(uint64_t x) {
    x ^= x >> 30;
    x *= 0xbf58476d1ce4e5b9ULL;
    x ^= x >> 27;
    x *= 0x94d049bb133111ebULL;
    return x ^ (x >> 31);
}

static int64_t tt_pyhash_int(int64_t v) {
    uint64_t a = v < 0 ? -(uint64_t)v : (uint64_t)v;
    int64_t h = (int64_t)(a % 2305843009213693951ULL);
    if (v < 0) h = -h;
    return h == -1 ? -2 : h;
}

static uint64_t tt_hash_int(int64_t *k) { return tt_mix((uint64_t)tt_pyhash_int(*k)); }
static uint64_t tt_hash_bool(bool *k) { return tt_mix((uint64_t)*k); }

static uint64_t tt_hash_str(tt_str *k) {
    uint64_t h = 0xcbf29ce484222325ULL;
    for (int64_t i = 0; i < k->len; i++) h = (h ^ (unsigned char)k->ptr[i]) * 0x100000001b3ULL;
    return tt_mix(h);
}

static bool tt_eq_int(int64_t *a, int64_t *b) { return *a == *b; }
static bool tt_eq_bool(bool *a, bool *b) { return *a == *b; }
static bool tt_eq_str(tt_str *a, tt_str *b) { return tt_str_eq(a, b); }
static bool tt_eq_float(double *a, double *b) { return *a == *b; }

typedef enum { TT_LT, TT_LE, TT_GT, TT_GE } tt_op;

static int tt_sign(int64_t a, int64_t b) { return (a > b) - (a < b); }
static bool tt_order(int c, tt_op op) {
    return op == TT_LT ? c < 0 : op == TT_LE ? c <= 0 : op == TT_GT ? c > 0 : c >= 0;
}
static bool tt_cmp_int(int64_t *a, int64_t *b, tt_op op) { return tt_order(tt_sign(*a, *b), op); }
static bool tt_cmp_bool(bool *a, bool *b, tt_op op) { return tt_order(tt_sign(*a, *b), op); }
static bool tt_cmp_str(tt_str *a, tt_str *b, tt_op op) { return tt_order(tt_str_cmp(a, b), op); }
static bool tt_cmp_float(double *a, double *b, tt_op op) {
    return op == TT_LT ? *a < *b : op == TT_LE ? *a <= *b : op == TT_GT ? *a > *b : *a >= *b;
}

static int64_t *tt_new_slots(int64_t n) {
    int64_t *s = tt_alloc((size_t)tt_size(0, n, sizeof(int64_t)));
    for (int64_t i = 0; i < n; i++) s[i] = -1;
    return s;
}


static uint32_t tt_utf8_decode(const char *p, int64_t w) {
    const unsigned char *u = (const unsigned char *)p;
    if (w == 1) return u[0];
    uint32_t c = u[0] & (0xFF >> (w + 1));
    for (int64_t k = 1; k < w; k++) c = (c << 6) | (u[k] & 0x3F);
    return c;
}

#ifdef TT_COUNT_ALLOCS
static void tt_check_offset(tt_str *s, int64_t index, int64_t b) {
    int64_t k = 0;
    for (int64_t i = 0; i < index; i++) k += tt_utf8_width((unsigned char)s->ptr[k]);
    if (k != b) tt_panic("internal error: a string index lost its place", 0);
}
#else
static void tt_check_offset(tt_str *s, int64_t index, int64_t b) { (void)s, (void)index, (void)b; }
#endif

static int64_t tt_str_offset(tt_str *s, int64_t count, int64_t index) {
    if (count == s->len) return index;
    int64_t from = 0, b = 0;
    if (count - index < index) {
        from = count;
        b = s->len;
    }
    bool near = tt_cursor.ptr == s->ptr && tt_cursor.len == s->len;
    if (near && llabs(tt_cursor.index - index) < llabs(from - index)) {
        from = tt_cursor.index;
        b = tt_cursor.byte;
    }
    for (; from < index; from++) b += tt_utf8_width((unsigned char)s->ptr[b]);
    for (; from > index; from--) b = tt_char_before(s, b, 0);
    tt_cursor.ptr = s->ptr;
    tt_cursor.len = s->len;
    tt_cursor.index = index;
    tt_cursor.byte = b;
    tt_check_offset(s, index, b);
    return b;
}

static const char TT_LIST_INDEX[] = "list index out of range";
static const char TT_LIST_STORE[] = "list assignment index out of range";

static bool tt_check_index(int64_t *i, int64_t n, const char *what, int line) {
    if (*i < 0) *i += n;
    if ((uint64_t)*i < (uint64_t)n) return true;
    tt_raise(TT_INDEX_ERROR, what, line);
    return false;
}

static int64_t tt_index_from(int64_t i, int64_t n) { return i < 0 ? i + n : i; }

static bool tt_fits_index(int64_t i, int64_t n) { return (uint64_t)i < (uint64_t)n; }

static int64_t tt_clamp_index(int64_t i, int64_t n) {
    if (i < 0) {
        i += n;
        if (i < 0) i = 0;
    }
    return i > n ? n : i;
}

static tt_str tt_str_index(tt_str *s, int64_t i, int line) {
    int64_t n = tt_str_len(s);
    if (!tt_check_index(&i, n, "string index out of range", line)) return (tt_str){0};
    int64_t b = tt_str_offset(s, n, i);
    return tt_str_known(s->ptr + b, tt_utf8_width((unsigned char)s->ptr[b]), 1);
}

static tt_str tt_str_slice(tt_str *s, int64_t a, int64_t b) {
    int64_t n = tt_str_len(s);
    a = tt_clamp_index(a, n);
    b = tt_clamp_index(b, n);
    if (b <= a) return tt_str_known("", 0, 0);
    int64_t from = tt_str_offset(s, n, a);
    int64_t to = tt_str_offset(s, n, b);
    return tt_str_known(s->ptr + from, to - from, b - a);
}

static tt_str tt_str_next(tt_str *s, int64_t *i) {
    int w = tt_utf8_width((unsigned char)s->ptr[*i]);
    tt_str r = tt_str_known(s->ptr + *i, w, 1);
    *i += w;
    return r;
}

static uint32_t tt_char_at(tt_str *s, int64_t b, int64_t *w) {
    *w = tt_utf8_width((unsigned char)s->ptr[b]);
    return tt_utf8_decode(s->ptr + b, *w);
}

static int64_t tt_skip(tt_str *s, int64_t b, bool space) {
    int64_t w;
    while (b < s->len && tt_is_space(tt_char_at(s, b, &w)) == space) b += w;
    return b;
}

static bool tt_str_split_next(tt_str *s, int64_t *i, tt_str *out) {
    int64_t b = tt_skip(s, *i, true);
    int64_t e = tt_skip(s, b, false);
    *i = e;
    if (b == e) return false;
    *out = tt_str_new(s->ptr + b, e - b);
    return true;
}

static int64_t tt_max_suffix(const unsigned char *x, int64_t m, bool flip, int64_t *period) {
    int64_t ms = -1, j = 0, k = 1, p = 1;
    while (j + k < m) {
        unsigned char a = x[j + k], b = x[ms + k];
        if (a == b) {
            if (k == p) { j += p; k = 1; }
            else k++;
        } else if ((a < b) != flip) { j += k; k = 1; p = j - ms; }
        else { ms = j; j = ms + 1; k = p = 1; }
    }
    *period = p;
    return ms;
}

typedef struct {
    const unsigned char *x;
    int64_t m, ell, per;
    bool periodic;
} tt_needle;

static tt_needle tt_needle_of(tt_str *sub) {
    tt_needle nd = {(const unsigned char *)sub->ptr, sub->len, -1, 1, true};
    if (nd.m == 0) return nd;
    int64_t p, q, i = tt_max_suffix(nd.x, nd.m, false, &p), j = tt_max_suffix(nd.x, nd.m, true, &q);
    nd.ell = i > j ? i : j;
    nd.per = i > j ? p : q;
    nd.periodic = memcmp(nd.x, nd.x + nd.per, (size_t)(nd.ell + 1)) == 0;
    if (!nd.periodic) nd.per = (nd.ell + 1 > nd.m - nd.ell - 1 ? nd.ell + 1 : nd.m - nd.ell - 1) + 1;
    return nd;
}

static int64_t tt_needle_find(tt_needle *nd, tt_str *s, int64_t from) {
    const unsigned char *x = nd->x, *y = (const unsigned char *)s->ptr;
    int64_t m = nd->m, n = s->len, ell = nd->ell, memory = -1;
    if (m == 0) return from <= n ? from : -1;
    for (int64_t at = from; at <= n - m;) {
        if (memory < 0) {
            const unsigned char *hit = memchr(y + at + ell + 1, x[ell + 1], (size_t)(n - m - at + 1));
            if (!hit) return -1;
            at = hit - y - ell - 1;
        }
        int64_t k = (ell > memory ? ell : memory) + 1;
        while (k < m && x[k] == y[at + k]) k++;
        if (k < m) {
            at += k - ell;
            memory = -1;
            continue;
        }
        k = ell;
        while (k > memory && x[k] == y[at + k]) k--;
        if (k <= memory) return at;
        at += nd->per;
        memory = nd->periodic ? m - nd->per - 1 : -1;
    }
    return -1;
}

static int64_t tt_str_find_from(tt_str *s, tt_str *sub, int64_t from) {
    if (sub->len == 1) {
        const char *hit = from < s->len ? memchr(s->ptr + from, sub->ptr[0], (size_t)(s->len - from)) : NULL;
        return hit ? hit - s->ptr : -1;
    }
    tt_needle nd = tt_needle_of(sub);
    return tt_needle_find(&nd, s, from);
}

#define TT_LEN(table) ((int64_t)(sizeof(table) / sizeof((table)[0])))

static int64_t tt_lower_bound(const uint32_t *keys, int64_t n, int64_t stride, uint32_t c) {
    int64_t lo = 0, hi = n;
    while (lo < hi) {
        int64_t mid = (lo + hi) / 2;
        if (keys[stride * mid] < c) lo = mid + 1;
        else hi = mid;
    }
    return lo;
}

static bool tt_in_ranges(uint32_t c, const uint32_t *r, int64_t n) {
    int64_t lo = tt_lower_bound(r + 1, n, 2, c);
    return lo < n && r[2 * lo] <= c;
}

static bool tt_str_startswith(tt_str *s, tt_str *p) {
    return p->len <= s->len && memcmp(s->ptr, p->ptr, (size_t)p->len) == 0;
}

static bool tt_str_endswith(tt_str *s, tt_str *p) {
    return p->len <= s->len && memcmp(s->ptr + s->len - p->len, p->ptr, (size_t)p->len) == 0;
}

static int64_t tt_str_find(tt_str *s, tt_str *sub) {
    int64_t k = tt_str_find_from(s, sub, 0);
    return k < 0 || s->chars == s->len ? k : tt_count_chars(s->ptr, k);
}

static int64_t tt_str_index_of(tt_str *s, tt_str *sub, int line) {
    int64_t k = tt_str_find(s, sub);
    if (k < 0) tt_raise(TT_VALUE_ERROR, "substring not found", line);
    return k;
}

static int64_t tt_str_count(tt_str *s, tt_str *sub) {
    if (sub->len == 0) return tt_str_len(s) + 1;
    tt_needle nd = tt_needle_of(sub);
    int64_t n = 0, k = 0;
    while ((k = tt_needle_find(&nd, s, k)) >= 0) {
        n++;
        k += sub->len;
    }
    return n;
}

static tt_str tt_str_replace(tt_str *s, tt_str *old, tt_str *repl) {
    int64_t n = tt_str_count(s, old);
    tt_str r = tt_str_alloc(tt_size(s->len, n, repl->len - old->len), s->chars + n * (repl->chars - old->chars));
    tt_needle nd = tt_needle_of(old);
    int64_t at = 0, from = 0, search = 0, k;
    while ((k = tt_needle_find(&nd, s, search)) >= 0) {
        at = tt_put(r.ptr, at, s->ptr + from, k - from);
        at = tt_put(r.ptr, at, repl->ptr, repl->len);
        from = k + old->len;
        if (old->len) search = from;
        else if (k == s->len) break;
        else search = k + tt_utf8_width((unsigned char)s->ptr[k]);
    }
    tt_put(r.ptr, at, s->ptr + from, s->len - from);
    return r;
}

static tt_str tt_repeat_str(tt_str *s, int64_t n, int line) {
    int64_t k = n > 0 && s->len ? n : 0;
    if (k && s->chars > INT64_MAX / k) {
        tt_raise(TT_OVERFLOW_ERROR, "repeated string is too long", line);
        return (tt_str){0};
    }
    if (!tt_size_fits(0, k, s->len, line)) return (tt_str){0};
    tt_str r = tt_str_alloc(tt_size(0, k, s->len), k * s->chars);
    for (int64_t c = 0; c < k; c++) memcpy(r.ptr + c * s->len, s->ptr, (size_t)s->len);
    return r;
}

static tt_str tt_str_join(tt_str *sep, tt_str *parts, int64_t n) {
    int64_t total = n > 0 ? tt_size(0, n - 1, sep->len) : 0, chars = n > 0 ? (n - 1) * sep->chars : 0;
    for (int64_t k = 0; k < n; k++) {
        total = tt_size(total, 1, parts[k].len);
        chars += parts[k].chars;
    }
    tt_str r = tt_str_alloc(total, chars);
    int64_t at = 0;
    for (int64_t k = 0; k < n; k++) {
        if (k) at = tt_put(r.ptr, at, sep->ptr, sep->len);
        at = tt_put(r.ptr, at, parts[k].ptr, parts[k].len);
    }
    return r;
}

static bool tt_strip_hit(tt_str *chars, uint32_t c) {
    if (!chars) return tt_is_space(c);
    int64_t w;
    for (int64_t k = 0; k < chars->len; k += w)
        if (tt_char_at(chars, k, &w) == c) return true;
    return false;
}

typedef enum { TT_LEFT = 1, TT_RIGHT = 2, TT_BOTH = TT_LEFT | TT_RIGHT } tt_sides;

static int64_t tt_strip_end(tt_str *s, tt_str *chars, int64_t b, int64_t e) {
    while (e > b) {
        int64_t k = tt_char_before(s, e, b);
        if (!tt_strip_hit(chars, tt_utf8_decode(s->ptr + k, e - k))) break;
        e = k;
    }
    return e;
}

static tt_str tt_str_strip(tt_str *s, tt_str *chars, tt_sides sides) {
    int64_t b = 0, e = s->len, w;
    while ((sides & TT_LEFT) && b < e && tt_strip_hit(chars, tt_char_at(s, b, &w))) b += w;
    if (sides & TT_RIGHT) e = tt_strip_end(s, chars, b, e);
    return tt_str_new(s->ptr + b, e - b);
}

#define TT_TOO_BIG "integer result does not fit in 64 bits"

static void tt_too_big(int line) { tt_raise(TT_OVERFLOW_ERROR, TT_TOO_BIG, line); }
#define TT_INT_LITERAL "invalid literal for int() with base 10: "

static bool tt_fits_add(int64_t a, int64_t b) {
    int64_t r;
    return !__builtin_add_overflow(a, b, &r);
}

static bool tt_fits_sub(int64_t a, int64_t b) {
    int64_t r;
    return !__builtin_sub_overflow(a, b, &r);
}

static bool tt_fits_mult(int64_t a, int64_t b) {
    int64_t r;
    return !__builtin_mul_overflow(a, b, &r);
}

static bool tt_fits_floordiv(int64_t a, int64_t b) { return a != INT64_MIN || b != -1; }

static bool tt_fits_pow(int64_t a, int64_t b) {
    int64_t r = 1;
    if (a == 0 || a == 1 || a == -1) return true;
    for (; b; b >>= 1) {
        if ((b & 1) && __builtin_mul_overflow(r, a, &r)) return false;
        if (b > 1 && __builtin_mul_overflow(a, a, &a)) return false;
    }
    return true;
}

static int64_t tt_pow_int(int64_t a, int64_t b) {
    uint64_t r = 1, x = (uint64_t)a;
    for (; b; b >>= 1, x *= x)
        if (b & 1) r *= x;
    return (int64_t)r;
}

static bool tt_fits_usub(int64_t a) { return a != INT64_MIN; }

static bool tt_fits_lshift(int64_t a, int64_t n) { return a == 0 || (n < 64 && ((int64_t)((uint64_t)a << n) >> n) == a); }

static int64_t tt_range_len(int64_t start, int64_t stop, int64_t step) {
    uint64_t n = 0;
    if (step > 0 && start < stop) n = ((uint64_t)stop - (uint64_t)start - 1) / (uint64_t)step + 1;
    if (step < 0 && start > stop) n = ((uint64_t)start - (uint64_t)stop - 1) / (0 - (uint64_t)step) + 1;
    return n > (uint64_t)INT64_MAX ? INT64_MAX : (int64_t)n;
}

static int64_t tt_range_at(int64_t start, int64_t step, int64_t k) {
    return (int64_t)((uint64_t)start + (uint64_t)k * (uint64_t)step);
}

static int64_t tt_floordiv(int64_t a, int64_t b) {
    if (b == -1) return -a;
    int64_t q = a / b;
    if ((a % b != 0) && ((a < 0) != (b < 0))) q--;
    return q;
}

static int64_t tt_mod(int64_t a, int64_t b) {
    if (b == -1) return 0;
    int64_t r = a % b;
    if (r != 0 && ((r < 0) != (b < 0))) r += b;
    return r;
}

static int64_t tt_lshift(int64_t a, int64_t n) { return n >= 64 ? 0 : (int64_t)((uint64_t)a << n); }

static int64_t tt_rshift(int64_t a, int64_t n) { return n >= 64 ? (a < 0 ? -1 : 0) : a >> n; }

static int tt_cmp_if(int64_t i, double d) {
    if (isnan(d)) return 2;
    double f = (double)i;
    if (f < d) return -1;
    if (f > d) return 1;
    if (d >= 9223372036854775808.0) return -1;
    int64_t di = (int64_t)d;
    return (i > di) - (i < di);
}

static int tt_cmp_fi(double d, int64_t i) {
    int c = tt_cmp_if(i, d);
    return c == 2 ? 2 : -c;
}

static double tt_fmod(double a, double b) {
    double r = fmod(a, b);
    if (r == 0.0) return copysign(0.0, b);
    return (r < 0.0) != (b < 0.0) ? r + b : r;
}

static double tt_ffloordiv(double a, double b) {
    if (b == 0.0) return floor(a / b);
    double r = fmod(a, b);
    double div = (a - r) / b;
    if (r != 0.0 && (r < 0.0) != (b < 0.0)) div -= 1.0;
    if (div == 0.0) return copysign(0.0, a / b);
    double q = floor(div);
    return div - q > 0.5 ? q + 1.0 : q;
}

static double tt_true_div(int64_t a, int64_t b) {
    uint64_t x = a < 0 ? 0 - (uint64_t)a : (uint64_t)a;
    uint64_t y = b < 0 ? 0 - (uint64_t)b : (uint64_t)b;
    bool negative = (a < 0) != (b < 0);
    if ((x < (UINT64_C(1) << 53) && y < (UINT64_C(1) << 53)) || x == 0 || y == 0) return (double)a / (double)b;
    int shift = 55 - (64 - __builtin_clzll(x)) + (64 - __builtin_clzll(y));
    if (shift < 0) shift = 0;
    unsigned __int128 n = (unsigned __int128)x << shift;
    uint64_t q = (uint64_t)(n / y) | (uint64_t)(n % y != 0);
    double r = ldexp((double)q, -shift);
    return negative ? -r : r;
}

static int64_t tt_float_to_int(double x, int line) {
    if (isnan(x)) tt_raise(TT_VALUE_ERROR, "cannot convert float NaN to integer", line);
    else if (isinf(x)) tt_raise(TT_OVERFLOW_ERROR, "cannot convert float infinity to integer", line);
    else if (!(x >= -0x1p63 && x < 0x1p63)) tt_too_big(line);
    else return (int64_t)x;
    return 0;
}

static int64_t tt_abs_int(int64_t x) { return x < 0 ? -x : x; }

static double tt_round_digits(double x, int64_t n, int line) {
    if (!isfinite(x) || x == 0 || n > 400) return x;
    char exact[64];
    snprintf(exact, sizeof exact, "%.40e", x);
    char *digits = exact + (x < 0), *e = strchr(exact, 'e');
    int64_t kept = atoi(e + 1) + 1 + (n < -400 ? -400 : n);
    if (kept >= 17) return x;
    if (kept < 0 || (kept == 0 && (digits[0] < '5' || (digits[0] == '5' && strspn(digits + 2, "0") == (size_t)(e - digits - 2)))))
        return copysign(0.0, x);
    char buf[64];
    if (kept == 0) snprintf(buf, sizeof buf, "%se%d", x < 0 ? "-1" : "1", atoi(e + 1) + 1);
    else snprintf(buf, sizeof buf, "%.*e", (int)kept - 1, x);
    double r = strtod(buf, NULL);
    if (isinf(r)) tt_raise(TT_OVERFLOW_ERROR, "rounded value too large to represent", line);
    return r;
}

static tt_str tt_encode_char(int64_t c, int line);

static tt_str tt_chr(int64_t c, bool c_int, int line) {
    if (c_int && (c < INT32_MIN || c > INT32_MAX)) tt_raise(TT_OVERFLOW_ERROR, "Python int too large to convert to C int", line);
    else if (c < 0 || c > 0x10FFFF) tt_raise(TT_VALUE_ERROR, "chr() arg not in range(0x110000)", line);
    else return tt_encode_char(c, line);
    return (tt_str){0};
}

static tt_str tt_encode_char(int64_t c, int line) {
    if (c >= 0xD800 && c <= 0xDFFF) {
        tt_raise(TT_VALUE_ERROR, "a surrogate cannot be a character of a UTF-8 string", line);
        return (tt_str){0};
    }
    char b[4];
    int64_t n = c < 0x80 ? 1 : c < 0x800 ? 2 : c < 0x10000 ? 3 : 4;
    b[0] = (char)(n == 1 ? c : (0xF00 >> n & 0xF0) | (c >> (6 * (n - 1))));
    for (int64_t k = 1; k < n; k++) b[k] = (char)(0x80 | ((c >> (6 * (n - 1 - k))) & 0x3F));
    return tt_str_new(b, n);
}

static int64_t tt_ord(tt_str *s, int line) {
    int64_t n = tt_str_len(s), w;
    if (n == 1) return tt_char_at(s, 0, &w);
    char msg[96];
    snprintf(msg, sizeof msg, "ord() expected a character, but string of length %lld found", (long long)n);
    tt_raise(TT_TYPE_ERROR, msg, line);
    return 0;
}

static bool tt_lt_int(int64_t *a, int64_t *b) { return *a < *b; }
static bool tt_lt_float(double *a, double *b) { return *a < *b; }
static bool tt_lt_str(tt_str *a, tt_str *b) { return tt_str_cmp(a, b) < 0; }
static tt_str tt_min_str(tt_str *a, tt_str *b) { return tt_copy_str(tt_lt_str(b, a) ? b : a); }
static tt_str tt_max_str(tt_str *a, tt_str *b) { return tt_copy_str(tt_lt_str(a, b) ? b : a); }
static int64_t tt_min_int(int64_t a, int64_t b) { return tt_lt_int(&b, &a) ? b : a; }
static int64_t tt_max_int(int64_t a, int64_t b) { return tt_lt_int(&a, &b) ? b : a; }
static double tt_min_float(double a, double b) { return tt_lt_float(&b, &a) ? b : a; }
static double tt_max_float(double a, double b) { return tt_lt_float(&a, &b) ? b : a; }

static void tt_repr_str(tt_str *s);
static void tt_key_error_str(tt_str *k, int line);
