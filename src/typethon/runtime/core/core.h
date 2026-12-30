#if defined(__GNUC__) && !defined(__clang__)
#pragma GCC optimize("no-ipa-bit-cp")
#endif
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#ifndef _XOPEN_SOURCE
#define _XOPEN_SOURCE 700
#endif
#ifndef _DEFAULT_SOURCE
#define _DEFAULT_SOURCE
#endif
#ifndef _DARWIN_C_SOURCE
#define _DARWIN_C_SOURCE
#endif
#include <errno.h>
#include <math.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <float.h>
#include <locale.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/random.h>
#include <sys/resource.h>
#include <unistd.h>

#ifdef __APPLE__
#define TT_LAST_SIGNAL 31
#else
#define TT_LAST_SIGNAL 64
#endif

#ifdef TT_MODULE
#define TT_THREAD _Thread_local
#else
#define TT_THREAD
#endif

#ifndef TT_PYTHON
#define TT_PYTHON 311
#endif

static uint64_t tt_signals_kept;

typedef struct tt_str {
    char *ptr;
    int64_t len;
    int64_t chars;
} tt_str;

static tt_str tt_no_str(void) { return (tt_str){(char *)tt_literals, 0, 0}; }

static int tt_isdigit(int c) { return c >= '0' && c <= '9'; }
static int tt_isupper(int c) { return c >= 'A' && c <= 'Z'; }
static int tt_islower(int c) { return c >= 'a' && c <= 'z'; }
static int tt_isalpha(int c) { return tt_isupper(c) || tt_islower(c); }
static int tt_isalnum(int c) { return tt_isalpha(c) || tt_isdigit(c); }
static int tt_isspace(int c) { return c == ' ' || (c >= '\t' && c <= '\r'); }
static int tt_tolower(int c) { return tt_isupper(c) ? c + ('a' - 'A') : c; }
static int tt_isxdigit(int c) { return tt_isdigit(c) || (tt_tolower(c) >= 'a' && tt_tolower(c) <= 'f'); }

static bool tt_is_continuation(unsigned char c) { return (c & 0xC0) == 0x80; }

static int64_t tt_count_chars(const char *p, int64_t n) {
    int64_t k = 0;
    for (int64_t i = 0; i < n; i++) k += !tt_is_continuation((unsigned char)p[i]);
    return k;
}

#define TT_MOST_ITEMS ((int64_t)1 << 47)

static size_t tt_io_most(size_t n) { return n < INT32_MAX ? n : INT32_MAX; }

#define TT_KNOWN(fact) \
    do { \
        if (!(fact)) __builtin_unreachable(); \
    } while (0)

static inline void tt_copy_bytes(char *to, const char *from, size_t n) {
    TT_KNOWN(n <= TT_MOST_ITEMS);
    if (n > 16) {
        memcpy(to, from, n);
    } else if (n >= 8) {
        uint64_t head, tail;
        memcpy(&head, from, 8);
        memcpy(&tail, from + n - 8, 8);
        memcpy(to, &head, 8);
        memcpy(to + n - 8, &tail, 8);
    } else if (n >= 4) {
        uint32_t head, tail;
        memcpy(&head, from, 4);
        memcpy(&tail, from + n - 4, 4);
        memcpy(to, &head, 4);
        memcpy(to + n - 4, &tail, 4);
    } else if (n) {
        char middle = from[n / 2], last = from[n - 1];
        to[0] = from[0];
        to[n / 2] = middle;
        to[n - 1] = last;
    }
}

static uint64_t tt_swar_fill(unsigned char b) { return UINT64_C(0x0101010101010101) * b; }

static uint64_t tt_swar_load(const char *p) {
    uint64_t w;
    memcpy(&w, p, sizeof w);
    return w;
}

static uint64_t tt_swar_has(uint64_t w, unsigned char b) {
    uint64_t x = w ^ tt_swar_fill(b);
    return (x - tt_swar_fill(1)) & ~x & tt_swar_fill(0x80);
}

static uint64_t tt_swar_below(uint64_t w, unsigned char b) { return (w - tt_swar_fill(b)) & ~w & tt_swar_fill(0x80); }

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

static bool tt_entropy(void *into, size_t n) {
    for (size_t at = 0; at < n; at += 256) {
        size_t left = n - at;
        if (getentropy((char *)into + at, left < 256 ? left : 256) != 0) return false;
    }
    return true;
}

static char tt_out_room[1 << 16];
static char *tt_out_buf = tt_out_room;
static size_t tt_out_start;
static size_t tt_out_len;
static size_t tt_out_size = sizeof tt_out_room;

static _Noreturn void tt_panic_exit(void) { _exit(101); }

static void tt_write_error(const char *msg, size_t n) {
    for (ssize_t written = 1; n > 0 && (written > 0 || (written < 0 && errno == EINTR));) {
        written = write(2, msg, tt_io_most(n));
        if (written > 0) msg += written, n -= (size_t)written;
    }
}

static _Noreturn void tt_out_failed(int error) {
    char msg[160];
    int n = snprintf(msg, sizeof msg, "panic: failed writing to stdout: %s\n", strerror(error));
    tt_write_error(msg, (size_t)n);
    tt_panic_exit();
}

static void tt_out_write(int fd) {
    while (tt_out_start < tt_out_len) {
        ssize_t n = write(fd, tt_out_buf + tt_out_start, tt_io_most(tt_out_len - tt_out_start));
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
static void (*tt_out_emptied)(void);
static bool (*tt_out_has)(const char *member, int line);
static bool (*tt_same_origin)(void *a, void *b);
static void tt_panic(const char *msg, int line);
static _Noreturn void tt_out_of_memory(void);

static void tt_out_grow(void) {
    char *wider = tt_out_size <= SIZE_MAX / 2 ? malloc(tt_out_size * 2) : NULL;
    if (!wider) {
        tt_out_len = 0;
        tt_out_of_memory();
    }
    memcpy(wider, tt_out_buf, tt_out_len);
    if (tt_out_buf != tt_out_room) free(tt_out_buf);
    tt_out_buf = wider;
    tt_out_size *= 2;
}

static void tt_out_send(void) {
    size_t n = tt_out_len;
    bool grown = tt_out_buf != tt_out_room;
    char *pending = grown ? tt_out_buf : malloc(n + 1);
    tt_out_len = 0;
    if (!pending) tt_out_of_memory();
    if (!grown) memcpy(pending, tt_out_buf, n);
    tt_out_buf = tt_out_room;
    tt_out_size = sizeof tt_out_room;
    size_t used = tt_out_sink(pending, n), kept = n - used;
    while (tt_out_size - tt_out_len < kept) tt_out_grow();
    memmove(tt_out_buf + kept, tt_out_buf, tt_out_len);
    memcpy(tt_out_buf, pending + used, kept);
    tt_out_len += kept;
    free(pending);
}

static void tt_out_flush(void) {
    if (!tt_out_sink) tt_out_write(1);
    else if (tt_out_len > 0) tt_out_send();
}

static _Noreturn void tt_out_of_memory(void) {
    tt_out_flush();
    static const char msg[] = "panic: out of memory\n";
    tt_write_error(msg, sizeof msg - 1);
    tt_panic_exit();
}

static void tt_out_drain(void) {
    tt_out_flush();
    if (tt_out_emptied) tt_out_emptied();
}

typedef struct {
    char *ptr;
    size_t len, cap;
} tt_text;

typedef struct {
    tt_text text;
    int64_t held;
    bool error, shut;
} tt_sink;

static tt_text *tt_out_into;
static tt_sink *tt_out_now;

static void tt_out_printed(void) {
    if (tt_out_sink && (tt_out_len > 0 || !tt_out_into)) tt_out_send();
}

static bool tt_out_by_line;
static void tt_text_put(tt_text *t, const char *p, size_t n);

static bool tt_out_aside(const char *p, size_t n) {
    if (!tt_out_into && !tt_out_now) return false;
    if (!tt_out_into && tt_out_now->error) tt_write_error(p, n);
    else tt_text_put(tt_out_into ? tt_out_into : &tt_out_now->text, p, n);
    return true;
}

static void tt_out_put(const char *p, size_t n) {
    if (tt_out_aside(p, n)) return;
    bool ends_line = tt_out_by_line && n > 0 && (memchr(p, '\n', n) || memchr(p, '\r', n));
    while (n > 0) {
        if (tt_out_len == tt_out_size && tt_out_sink) tt_out_grow();
        else if (tt_out_len == tt_out_size) tt_out_flush();
        size_t room = tt_out_size - tt_out_len, k = n < room ? n : room;
        memcpy(tt_out_buf + tt_out_len, p, k);
        tt_out_len += k;
        p += k;
        n -= k;
    }
    if (ends_line) tt_out_flush();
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

static void (*tt_exit_hooks[6])(void);
static int tt_exit_count;

static void tt_on_exit(void (*hook)(void)) {
    for (int i = 0; i < tt_exit_count; i++)
        if (tt_exit_hooks[i] == hook) return;
    tt_exit_hooks[tt_exit_count++] = hook;
}

static void tt_run_exit_hooks(void) {
    for (int i = tt_exit_count; i-- > 0;) tt_exit_hooks[i]();
}

#ifdef TT_COUNT_ALLOCS
static int64_t tt_live_blocks = 0;
#define TT_COUNT(n) (tt_live_blocks += (n))
static void tt_check_allocs(void) {
    tt_run_exit_hooks();
    if (tt_live_blocks != 0) {
        tt_out_flush();
        fprintf(stderr, "typethon: %lld blocks still allocated at exit\n", (long long)tt_live_blocks);
        exit(102);
    }
}
#else
#define TT_COUNT(n) ((void)0)
static void tt_check_allocs(void) {
    tt_run_exit_hooks();
}
#endif

static void tt_err_line(tt_str said) {
    fwrite(said.ptr, 1, (size_t)said.len, stderr);
    fputc('\n', stderr);
}

static void tt_panic_str(tt_str msg, int line) {
    tt_out_flush();
    if (line > 0) fprintf(stderr, "panic at line %d: ", line);
    else fprintf(stderr, "panic: ");
    tt_err_line(msg);
    tt_panic_exit();
}

static void tt_panic(const char *msg, int line) { tt_panic_str(tt_str_view(msg, (int64_t)strlen(msg)), line); }
