#ifndef _XOPEN_SOURCE
#define _XOPEN_SOURCE 700
#endif
#include <ctype.h>
#include <math.h>
#include <signal.h>
#include <stdarg.h>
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
} tt_str;

static char tt_out_buf[1 << 16];
static size_t tt_out_start, tt_out_len;

static void tt_out_write(int fd) {
    while (tt_out_start < tt_out_len) {
        ssize_t n = write(fd, tt_out_buf + tt_out_start, tt_out_len - tt_out_start);
        if (n <= 0) break;
        tt_out_start += (size_t)n;
    }
    tt_out_start = tt_out_len = 0;
}

static size_t (*tt_out_sink)(const char *p, size_t n);
static void tt_panic(const char *msg, int line);

static void tt_out_flush(void) {
    if (!tt_out_sink) {
        tt_out_write(1);
        return;
    }
    size_t n = tt_out_len;
    if (n == 0) return;
    char *pending = malloc(n);
    tt_out_len = 0;
    if (!pending) tt_panic("out of memory", 0);
    memcpy(pending, tt_out_buf, n);
    size_t used = tt_out_sink(pending, n), kept = n - used;
    memmove(tt_out_buf + kept, tt_out_buf, tt_out_len);
    memcpy(tt_out_buf, pending + used, kept);
    tt_out_len += kept;
    free(pending);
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

static _Noreturn void tt_panic_exit(void) { _exit(101); }

static void tt_panic_str(tt_str msg, int line) {
    tt_out_flush();
    fprintf(stderr, "panic at line %d: %.*s\n", line, (int)msg.len, msg.ptr);
    tt_panic_exit();
}

static void tt_panic(const char *msg, int line) { tt_panic_str((tt_str){(char *)msg, (int64_t)strlen(msg)}, line); }

typedef enum {
    TT_ASSERTION_ERROR,
    TT_EXCEPTION,
    TT_INDEX_ERROR,
    TT_KEY_ERROR,
    TT_MEMORY_ERROR,
    TT_NOT_IMPLEMENTED_ERROR,
    TT_OVERFLOW_ERROR,
    TT_RECURSION_ERROR,
    TT_RUNTIME_ERROR,
    TT_TYPE_ERROR,
    TT_VALUE_ERROR,
    TT_ZERO_DIVISION_ERROR,
} tt_error;

static bool tt_unwinding;
static tt_error tt_raised;
static int tt_raised_line;
static tt_str tt_raised_text;

typedef enum { TT_NO_KEY, TT_INT_KEY, TT_BOOL_KEY, TT_STR_KEY, TT_NO_ARGS } tt_key_kind;

static tt_key_kind tt_raised_key;
static int64_t tt_raised_int;
static tt_str tt_raised_str;

static void tt_keep(tt_str *into, tt_str from, int line) {
    char *text = realloc(into->ptr, (size_t)from.len + 1);
    if (!text) tt_panic("out of memory", line);
    memcpy(text, from.ptr, (size_t)from.len);
    *into = (tt_str){text, from.len};
}

static void tt_raise_str(tt_error error, tt_str msg, int line) {
    if (tt_unwinding) return;
    tt_keep(&tt_raised_text, msg, line);
    tt_raised = error;
    tt_raised_line = line;
    tt_raised_key = TT_NO_KEY;
    tt_unwinding = true;
}

static void tt_raise_key(tt_key_kind kind, int64_t k, tt_str text, int line) {
    if (tt_unwinding) return;
    tt_raise_str(TT_KEY_ERROR, text, line);
    tt_raised_key = kind;
    tt_raised_int = k;
}

static void tt_key_error_int(int64_t k, int line) {
    char text[24];
    tt_raise_key(TT_INT_KEY, k, (tt_str){text, snprintf(text, sizeof text, "%lld", (long long)k)}, line);
}

static void tt_key_error_bool(bool k, int line) {
    tt_raise_key(TT_BOOL_KEY, k, k ? (tt_str){(char *)"True", 4} : (tt_str){(char *)"False", 5}, line);
}

static void tt_raise(tt_error error, const char *msg, int line) {
    tt_raise_str(error, (tt_str){(char *)msg, (int64_t)strlen(msg)}, line);
}

static void tt_report(void) {
    tt_unwinding = false;
    tt_panic_str(tt_raised_text, tt_raised_line);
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
        write(2, msg, sizeof msg - 1);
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
    if (!p) tt_panic("out of memory", 0);
    if (!old) TT_COUNT(1);
    return p;
}

static void *tt_alloc(size_t n) { return tt_realloc(NULL, n); }

static void tt_text_put(tt_text *t, const char *p, size_t n) {
    if (n == 0) return;
    if (t->len + n > t->cap) {
        t->cap = (t->len + n) * 2;
        t->ptr = tt_realloc(t->ptr, t->cap);
    }
    memcpy(t->ptr + t->len, p, n);
    t->len += n;
}

static int64_t tt_size(int64_t base, int64_t count, int64_t each, int line) {
    int64_t product = 0, total = 0;
    bool overflow = __builtin_mul_overflow(count, each, &product);
    if (overflow || __builtin_add_overflow(base, product, &total) || total < 0) tt_panic("out of memory", line);
    return total;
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

static tt_str tt_str_alloc(int64_t n) {
    tt_str r;
    r.ptr = tt_alloc((size_t)n);
    r.len = n;
    return r;
}

static int64_t tt_put(char *dst, int64_t at, const char *src, int64_t n) {
    if (n) memcpy(dst + at, src, (size_t)n);
    return at + n;
}

static tt_str tt_str_new(const char *s, int64_t n) {
    tt_str r = tt_str_alloc(n);
    if (n) memcpy(r.ptr, s, (size_t)n);
    return r;
}

static void tt_drop_str(tt_str *s) { tt_free(s->ptr); }

static void tt_raise_owned(tt_error error, tt_str msg, int line) {
    tt_raise_str(error, msg, line);
    tt_drop_str(&msg);
}

static tt_str tt_copy_str(tt_str *s) { return tt_str_new(s->ptr, s->len); }

static void tt_extend_str(tt_str *a, tt_str *b) {
    a->ptr = tt_realloc(a->ptr, (size_t)tt_size(a->len, 1, b->len, 0));
    a->len = tt_put(a->ptr, a->len, b->ptr, b->len);
}

static tt_str tt_concat_str(tt_str *a, tt_str *b) {
    tt_str r = tt_str_alloc(tt_size(a->len, 1, b->len, 0));
    tt_put(r.ptr, tt_put(r.ptr, 0, a->ptr, a->len), b->ptr, b->len);
    return r;
}

static int64_t tt_str_capacity(int64_t n) {
    int64_t c = 16;
    while (c < n) c = tt_size(0, c, 2, 0);
    return c;
}

static void tt_str_push(tt_str *acc, tt_str *piece) {
    int64_t n = tt_size(acc->len, 1, piece->len, 0);
    if (acc->len == 0 || tt_str_capacity(acc->len) < n) acc->ptr = tt_realloc(acc->ptr, (size_t)tt_str_capacity(n));
    if (piece->len) memcpy(acc->ptr + acc->len, piece->ptr, (size_t)piece->len);
    acc->len = n;
}

static int tt_str_cmp(tt_str *a, tt_str *b) {
    int64_t n = a->len < b->len ? a->len : b->len;
    int c = n ? memcmp(a->ptr, b->ptr, (size_t)n) : 0;
    if (c) return c;
    return (a->len > b->len) - (a->len < b->len);
}

static int tt_utf8_width(unsigned char c) { return c < 0x80 ? 1 : c < 0xE0 ? 2 : c < 0xF0 ? 3 : 4; }

static bool tt_is_continuation(unsigned char c) { return (c & 0xC0) == 0x80; }

static bool tt_is_space(uint32_t c);

static int64_t tt_str_len(tt_str *s) {
    int64_t n = 0;
    for (int64_t i = 0; i < s->len; i++) n += !tt_is_continuation((unsigned char)s->ptr[i]);
    return n;
}

static bool tt_str_eq(tt_str *a, tt_str *b) { return a->len == b->len && tt_str_cmp(a, b) == 0; }

static uint64_t tt_mix(uint64_t x) {
    x ^= x >> 30;
    x *= 0xbf58476d1ce4e5b9ULL;
    x ^= x >> 27;
    x *= 0x94d049bb133111ebULL;
    return x ^ (x >> 31);
}

static uint64_t tt_hash_int(int64_t *k) { return tt_mix((uint64_t)*k); }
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
    int64_t *s = tt_alloc((size_t)tt_size(0, n, sizeof(int64_t), 0));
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

static int64_t tt_str_offset(tt_str *s, int64_t count, int64_t index) {
    if (count == s->len) return index;
    int64_t b = 0;
    while (index-- > 0) b += tt_utf8_width((unsigned char)s->ptr[b]);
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
    return tt_str_new(s->ptr + b, tt_utf8_width((unsigned char)s->ptr[b]));
}

static tt_str tt_str_slice(tt_str *s, int64_t a, int64_t b) {
    int64_t n = tt_str_len(s);
    a = tt_clamp_index(a, n);
    b = tt_clamp_index(b, n);
    if (b <= a) return tt_str_new("", 0);
    int64_t from = tt_str_offset(s, n, a);
    int64_t to = tt_str_offset(s, n, b);
    return tt_str_new(s->ptr + from, to - from);
}

static tt_str tt_str_next(tt_str *s, int64_t *i) {
    int w = tt_utf8_width((unsigned char)s->ptr[*i]);
    tt_str r = tt_str_new(s->ptr + *i, w);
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

static int64_t tt_str_find_from(tt_str *s, tt_str *sub, int64_t from) {
    for (int64_t k = from; k + sub->len <= s->len; k++)
        if (memcmp(s->ptr + k, sub->ptr, (size_t)sub->len) == 0) return k;
    return -1;
}

static bool tt_in_ranges(uint32_t c, const uint32_t *r, int64_t n) {
    int64_t lo = 0, hi = n;
    while (lo < hi) {
        int64_t mid = (lo + hi) / 2;
        if (r[2 * mid + 1] < c) lo = mid + 1;
        else hi = mid;
    }
    return lo < n && r[2 * lo] <= c;
}

static bool tt_str_startswith(tt_str *s, tt_str *p) {
    return p->len <= s->len && memcmp(s->ptr, p->ptr, (size_t)p->len) == 0;
}

static bool tt_str_endswith(tt_str *s, tt_str *p) {
    return p->len <= s->len && memcmp(s->ptr + s->len - p->len, p->ptr, (size_t)p->len) == 0;
}

static int64_t tt_str_find(tt_str *s, tt_str *sub) {
    int64_t k = tt_str_find_from(s, sub, 0), n = 0;
    if (k < 0) return -1;
    for (int64_t i = 0; i < k; i++) n += !tt_is_continuation((unsigned char)s->ptr[i]);
    return n;
}

static int64_t tt_str_index_of(tt_str *s, tt_str *sub, int line) {
    int64_t k = tt_str_find(s, sub);
    if (k < 0) tt_raise(TT_VALUE_ERROR, "substring not found", line);
    return k;
}

static int64_t tt_str_count(tt_str *s, tt_str *sub) {
    if (sub->len == 0) return tt_str_len(s) + 1;
    int64_t n = 0, k = 0;
    while ((k = tt_str_find_from(s, sub, k)) >= 0) {
        n++;
        k += sub->len;
    }
    return n;
}

static tt_str tt_str_replace(tt_str *s, tt_str *old, tt_str *repl) {
    int64_t n = tt_str_count(s, old);
    tt_str r = tt_str_alloc(tt_size(s->len, n, repl->len - old->len, 0));
    int64_t at = 0, from = 0, search = 0, k;
    while ((k = tt_str_find_from(s, old, search)) >= 0) {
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
    int64_t k = n > 0 ? n : 0;
    if (k && tt_str_len(s) > INT64_MAX / k) {
        tt_raise(TT_OVERFLOW_ERROR, "repeated string is too long", line);
        return (tt_str){0};
    }
    if (!tt_size_fits(0, k, s->len, line)) return (tt_str){0};
    tt_str r = tt_str_alloc(tt_size(0, k, s->len, line));
    for (int64_t c = 0; c < k; c++) memcpy(r.ptr + c * s->len, s->ptr, (size_t)s->len);
    return r;
}

static tt_str tt_str_join(tt_str *sep, tt_str *parts, int64_t n) {
    int64_t total = n > 0 ? tt_size(0, n - 1, sep->len, 0) : 0;
    for (int64_t k = 0; k < n; k++) total = tt_size(total, 1, parts[k].len, 0);
    tt_str r = tt_str_alloc(total);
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

static tt_str tt_str_strip(tt_str *s, tt_str *chars, tt_sides sides) {
    int64_t b = 0, e = s->len, w;
    while ((sides & TT_LEFT) && b < e && tt_strip_hit(chars, tt_char_at(s, b, &w))) b += w;
    while ((sides & TT_RIGHT) && e > b) {
        int64_t k = e - 1;
        while (k > b && tt_is_continuation((unsigned char)s->ptr[k])) k--;
        if (!tt_strip_hit(chars, tt_utf8_decode(s->ptr + k, e - k))) break;
        e = k;
    }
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

static tt_str tt_chr(int64_t c, int line) {
    if (c < INT32_MIN || c > INT32_MAX) tt_raise(TT_OVERFLOW_ERROR, "Python int too large to convert to C int", line);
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

static int tt_shortest_digits(double ax, char *digits, size_t size) {
    char buf[40];
    for (int p = 1;; p++) {
        snprintf(buf, sizeof buf, "%.*e", p - 1, ax);
        double near = strtod(buf, NULL);
        int exponent = atoi(strchr(buf, 'e') + 1);
        long long m = 0;
        for (char *c = buf; *c != 'e'; c++)
            if (*c != '.') m = m * 10 + (*c - '0');
        if (near != ax) {
            m += near < ax ? 1 : -1;
            snprintf(buf, sizeof buf, "%llde%d", m, exponent - (p - 1));
            if (strtod(buf, NULL) != ax) continue;
        }
        int n = snprintf(digits, size, "%lld", m);
        exponent += n - p;
        while (n > 1 && digits[n - 1] == '0') digits[--n] = '\0';
        return exponent;
    }
}

static void tt_format_float(char *buf, size_t size, double x) {
    if (isnan(x)) {
        snprintf(buf, size, "nan");
        return;
    }
    if (isinf(x)) {
        snprintf(buf, size, x > 0 ? "inf" : "-inf");
        return;
    }
    char digits[24];
    int exponent = tt_shortest_digits(fabs(x), digits, sizeof digits);
    int n = (int)strlen(digits);
    int at = snprintf(buf, size, "%s", signbit(x) ? "-" : "");
    if (exponent < -4 || exponent >= 16) {
        snprintf(buf + at, size - (size_t)at, "%c%s%se%c%02d", digits[0], n > 1 ? "." : "", digits + 1,
                 exponent < 0 ? '-' : '+', abs(exponent));
        return;
    }
    if (exponent < 0) {
        at += snprintf(buf + at, size - (size_t)at, "0.");
        for (int i = 1; i < -exponent; i++) buf[at++] = '0';
        snprintf(buf + at, size - (size_t)at, "%s", digits);
        return;
    }
    for (int i = 0; i <= exponent; i++) buf[at++] = i < n ? digits[i] : '0';
    snprintf(buf + at, size - (size_t)at, ".%s", n > exponent + 1 ? digits + exponent + 1 : "0");
}

static tt_str tt_str_from_int(int64_t x) {
    char buf[32];
    int n = snprintf(buf, sizeof buf, "%lld", (long long)x);
    return tt_str_new(buf, n);
}

static tt_str tt_str_from_float(double x) {
    char buf[64];
    tt_format_float(buf, sizeof buf, x);
    return tt_str_new(buf, (int64_t)strlen(buf));
}

static tt_str tt_str_from_bool(bool x) { return x ? tt_str_new("True", 4) : tt_str_new("False", 5); }

static tt_str tt_fmt_group(tt_str s, char sep, int every) {
    int64_t b = (s.len && (s.ptr[0] == '-' || s.ptr[0] == '+' || s.ptr[0] == ' ')) ? 1 : 0;
    if (b + 1 < s.len && s.ptr[b] == '0' && strchr("bBoOxX", s.ptr[b + 1])) b += 2;
    int64_t e = b;
    while (e < s.len && (isxdigit((unsigned char)s.ptr[e]) && (every == 4 || isdigit((unsigned char)s.ptr[e])))) e++;
    int64_t n = e - b, extra = n > 0 ? (n - 1) / every : 0;
    if (!sep || extra == 0) return s;
    tt_str r = tt_str_alloc(tt_size(s.len, 1, extra, 0));
    int64_t at = tt_put(r.ptr, 0, s.ptr, b);
    for (int64_t i = b; i < e; i++) {
        if (i > b && (e - i) % every == 0) r.ptr[at++] = sep;
        r.ptr[at++] = s.ptr[i];
    }
    tt_put(r.ptr, at, s.ptr + e, s.len - e);
    tt_free(s.ptr);
    return r;
}

static tt_str tt_fmt_trim(tt_str s, bool keep_digit) {
    char *e = memchr(s.ptr, 'e', (size_t)s.len);
    int64_t end = e ? e - s.ptr : s.len, cut = end;
    if (!memchr(s.ptr, '.', (size_t)end)) return s;
    while (cut > 0 && s.ptr[cut - 1] == '0') cut--;
    if (s.ptr[cut - 1] == '.') cut = keep_digit ? cut + 1 : cut - 1;
    memmove(s.ptr + cut, s.ptr + end, (size_t)(s.len - end));
    s.len -= end - cut;
    return s;
}

static tt_str tt_fmt_printf(const char *head, bool alt, int64_t digits, char conv, double x) {
    char fmt[32];
    snprintf(fmt, sizeof fmt, "%%%s%s.%lld%c", head, alt ? "#" : "", (long long)digits, conv);
    int n = snprintf(NULL, 0, fmt, x);
    tt_str s;
    s.ptr = tt_alloc((size_t)tt_size(n, 1, 3, 0));
    snprintf(s.ptr, (size_t)n + 1, fmt, x);
    s.len = n;
    return s;
}

static tt_str tt_fmt_general(double v, int64_t p, const char *head, bool alt) {
    if (p == 0) p = 1;
    tt_str probe = tt_fmt_printf("", false, p - 1, 'e', v);
    int x = atoi(memchr(probe.ptr, 'e', (size_t)probe.len) + 1);
    tt_free(probe.ptr);
    if (x < -4 || x >= p - 1) {
        tt_str s = tt_fmt_printf(head, alt, p - 1, 'e', v);
        return alt ? s : tt_fmt_trim(s, false);
    }
    tt_str s = tt_fmt_printf(head, alt, p - 1 - x, 'f', v);
    return alt ? s : tt_fmt_trim(s, true);
}

static tt_str tt_fmt_float(double v, char type, int64_t prec, char sign, bool alt, char sep) {
    char head[8] = "";
    if (sign == '+' || sign == ' ') head[0] = sign;
    if (isnan(v)) {
        char buf[8];
        int n = snprintf(buf, sizeof buf, "%s%s%s", head, strchr("EFG", type) && type ? "NAN" : "nan", type == '%' ? "%" : "");
        return tt_str_new(buf, n);
    }
    tt_str s;
    if (!type && prec < 0) {
        tt_str r = tt_str_from_float(v);
        char *e = alt ? memchr(r.ptr, 'e', (size_t)r.len) : NULL;
        if (e && !memchr(r.ptr, '.', (size_t)(e - r.ptr))) {
            tt_str d = tt_str_alloc(tt_size(r.len, 1, 1, 0));
            int64_t k = tt_put(d.ptr, 0, r.ptr, e - r.ptr);
            d.ptr[k] = '.';
            tt_put(d.ptr, k + 1, r.ptr + k, r.len - k);
            tt_free(r.ptr);
            r = d;
        }
        if (!head[0] || v < 0 || (v == 0 && signbit(v))) s = r;
        else {
            s = tt_str_alloc(tt_size(r.len, 1, 1, 0));
            s.ptr[0] = head[0];
            tt_put(s.ptr, 1, r.ptr, r.len);
            tt_free(r.ptr);
        }
    } else if (!type && !isinf(v)) {
        s = tt_fmt_general(v, prec, head, alt);
    } else {
        char conv = type == '%' || !type ? 'f' : type;
        s = tt_fmt_printf(head, alt, prec < 0 ? 6 : prec, conv, type == '%' ? v * 100.0 : v);
        if (type == '%') s.ptr[s.len++] = '%';
    }
    return sep ? tt_fmt_group(s, sep, 3) : s;
}

static tt_str tt_fmt_int(int64_t v, char type, char sign, bool alt, char sep, int line) {
    char buf[96];
    int64_t at = sizeof buf;
    if (type == 'c') {
        if (v >= 0 && v <= 0x10FFFF) return tt_encode_char(v, line);
        tt_raise(TT_OVERFLOW_ERROR, "%c arg not in range(0x110000)", line);
        return (tt_str){0};
    }
    int base = type == 'b' ? 2 : type == 'o' ? 8 : (type == 'x' || type == 'X') ? 16 : 10;
    const char *digits = type == 'X' ? "0123456789ABCDEF" : "0123456789abcdef";
    uint64_t u = v < 0 ? 0 - (uint64_t)v : (uint64_t)v;
    do {
        buf[--at] = digits[u % (uint64_t)base];
        u /= (uint64_t)base;
    } while (u);
    if (alt && base != 10) {
        buf[--at] = type == 'X' ? 'X' : type == 'x' ? 'x' : type;
        buf[--at] = '0';
    }
    if (v < 0) buf[--at] = '-';
    else if (sign == '+' || sign == ' ') buf[--at] = sign;
    tt_str s = tt_str_new(buf + at, (int64_t)sizeof buf - at);
    return sep ? tt_fmt_group(s, sep, base == 10 ? 3 : 4) : s;
}

static tt_str tt_fmt_cut(tt_str s, int64_t prec) {
    if (prec < 0) return s;
    int64_t b = 0;
    while (b < s.len && prec-- > 0) b += tt_utf8_width((unsigned char)s.ptr[b]);
    s.len = b;
    return s;
}

static tt_str tt_pad_around(tt_str s, const char *fill, int64_t fill_len, int64_t k, int64_t left, int64_t pad,
                            int line) {
    if (!tt_size_fits(s.len, pad, fill_len, line)) {
        tt_free(s.ptr);
        return (tt_str){0};
    }
    tt_str r = tt_str_alloc(tt_size(s.len, pad, fill_len, line));
    int64_t at = tt_put(r.ptr, 0, s.ptr, k);
    for (int64_t i = 0; i < left; i++) at = tt_put(r.ptr, at, fill, fill_len);
    at = tt_put(r.ptr, at, s.ptr + k, s.len - k);
    for (int64_t i = left; i < pad; i++) at = tt_put(r.ptr, at, fill, fill_len);
    tt_free(s.ptr);
    return r;
}

static tt_str tt_fmt_pad(tt_str s, const char *fill, int64_t fill_len, char align, int64_t width, int line) {
    int64_t n = tt_str_len(&s);
    if (n >= width) return s;
    int64_t pad = width - n, left = align == '<' ? 0 : align == '^' ? pad / 2 : pad, k = 0;
    if (align == '=') {
        if (s.len && strchr("+- ", s.ptr[0])) k = 1;
        if (k + 1 < s.len && s.ptr[k] == '0' && strchr("bBoOxX", s.ptr[k + 1])) k += 2;
    }
    return tt_pad_around(s, fill, fill_len, k, left, pad, line);
}

static tt_str tt_str_justify(tt_str *s, int64_t width, tt_str *fill, char how, int line) {
    if (tt_str_len(fill) != 1) {
        tt_raise(TT_TYPE_ERROR, "The fill character must be exactly one character long", line);
        return (tt_str){0};
    }
    int64_t n = tt_str_len(s);
    if (n >= width) return tt_copy_str(s);
    int64_t pad = width - n, left = how == '<' ? 0 : how == '>' ? pad : pad / 2 + (pad & width & 1);
    return tt_pad_around(tt_copy_str(s), fill->ptr, fill->len, 0, left, pad, line);
}

static tt_str tt_str_zfill(tt_str *s, int64_t width, int line) {
    int64_t n = tt_str_len(s);
    if (n >= width) return tt_copy_str(s);
    int64_t k = s->len && (s->ptr[0] == '+' || s->ptr[0] == '-');
    return tt_pad_around(tt_copy_str(s), "0", 1, k, width - n, width - n, line);
}

static void tt_print_int(int64_t x) { tt_out_format("%lld", (long long)x); }

static void tt_print_float(double x) {
    char buf[64];
    tt_format_float(buf, sizeof buf, x);
    tt_out_text(buf);
}

static void tt_print_bool(bool x) { tt_out_text(x ? "True" : "False"); }

static void tt_print_str(tt_str *s) { tt_out_put(s->ptr, (size_t)s->len); }

static void tt_repr_str(tt_str *s);
static void tt_key_error_str(tt_str *k, int line);
