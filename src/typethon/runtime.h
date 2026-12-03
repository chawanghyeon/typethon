#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct tt_str {
    char *ptr;
    int64_t len;
} tt_str;

#ifdef TT_COUNT_ALLOCS
static int64_t tt_live_blocks = 0;
#define TT_COUNT(n) (tt_live_blocks += (n))
static void tt_check_allocs(void) {
    if (tt_live_blocks != 0) {
        fflush(stdout);
        fprintf(stderr, "typethon: %lld blocks still allocated at exit\n", (long long)tt_live_blocks);
        exit(102);
    }
}
#else
#define TT_COUNT(n) ((void)0)
static void tt_check_allocs(void) {}
#endif

static void tt_panic(const char *msg, int line) {
    fflush(stdout);
    fprintf(stderr, "panic at line %d: %s\n", line, msg);
    exit(101);
}

static void *tt_alloc(size_t n) {
    void *p = malloc(n ? n : 1);
    if (!p) tt_panic("out of memory", 0);
    TT_COUNT(1);
    return p;
}

static void *tt_realloc(void *old, size_t n) {
    void *p = realloc(old, n ? n : 1);
    if (!p) tt_panic("out of memory", 0);
    if (!old) TT_COUNT(1);
    return p;
}

static void tt_free(void *p) {
    if (p) TT_COUNT(-1);
    free(p);
}

static tt_str tt_str_new(const char *s, int64_t n) {
    tt_str r;
    r.ptr = tt_alloc((size_t)n);
    memcpy(r.ptr, s, (size_t)n);
    r.len = n;
    return r;
}

static void tt_drop_str(tt_str *s) {
    tt_free(s->ptr);
    s->ptr = NULL;
    s->len = 0;
}

static tt_str tt_copy_str(tt_str *s) { return tt_str_new(s->ptr, s->len); }

static tt_str tt_str_concat(tt_str *a, tt_str *b) {
    tt_str r;
    r.len = a->len + b->len;
    r.ptr = tt_alloc((size_t)r.len);
    memcpy(r.ptr, a->ptr, (size_t)a->len);
    memcpy(r.ptr + a->len, b->ptr, (size_t)b->len);
    return r;
}

static int tt_str_cmp(tt_str *a, tt_str *b) {
    int64_t n = a->len < b->len ? a->len : b->len;
    int c = n ? memcmp(a->ptr, b->ptr, (size_t)n) : 0;
    if (c) return c;
    return (a->len > b->len) - (a->len < b->len);
}

static int64_t tt_str_len(tt_str *s) {
    int64_t n = 0;
    for (int64_t i = 0; i < s->len; i++) n += ((unsigned char)s->ptr[i] & 0xC0) != 0x80;
    return n;
}

static bool tt_str_eq(tt_str *a, tt_str *b) { return a->len == b->len && tt_str_cmp(a, b) == 0; }

static int64_t tt_floordiv(int64_t a, int64_t b, int line) {
    if (b == 0) tt_panic("integer division or modulo by zero", line);
    if (b == -1) return (int64_t)(0 - (uint64_t)a);
    int64_t q = a / b;
    if ((a % b != 0) && ((a < 0) != (b < 0))) q--;
    return q;
}

static int64_t tt_mod(int64_t a, int64_t b, int line) {
    if (b == 0) tt_panic("integer division or modulo by zero", line);
    if (b == -1) return 0;
    int64_t r = a % b;
    if (r != 0 && ((r < 0) != (b < 0))) r += b;
    return r;
}

static double tt_fmod(double a, double b) {
    double r = fmod(a, b);
    if (r != 0.0 && ((r < 0.0) != (b < 0.0))) r += b;
    return r;
}

static int64_t tt_float_to_int(double x, int line) {
    if (!(x > -9223372036854775809.0 && x < 9223372036854775808.0)) tt_panic("cannot convert float to int", line);
    return (int64_t)x;
}

static int64_t tt_abs_int(int64_t x) { return x < 0 ? (int64_t)(0 - (uint64_t)x) : x; }
static int64_t tt_min_int(int64_t a, int64_t b) { return b < a ? b : a; }
static int64_t tt_max_int(int64_t a, int64_t b) { return b > a ? b : a; }
static double tt_min_float(double a, double b) { return b < a ? b : a; }
static double tt_max_float(double a, double b) { return b > a ? b : a; }

static void tt_format_float(char *buf, size_t size, double x) {
    if (isnan(x)) {
        snprintf(buf, size, "nan");
        return;
    }
    if (isinf(x)) {
        snprintf(buf, size, x > 0 ? "inf" : "-inf");
        return;
    }
    int digits = 17;
    for (int p = 1; p <= 17; p++) {
        snprintf(buf, size, "%.*e", p - 1, x);
        if (strtod(buf, NULL) == x) {
            digits = p;
            break;
        }
    }
    snprintf(buf, size, "%.*e", digits - 1, x);
    int exponent = atoi(strchr(buf, 'e') + 1);
    if (exponent < -4 || exponent >= 16) {
        snprintf(buf, size, "%.*e", digits - 1, x);
        return;
    }
    int decimals = digits - 1 - exponent;
    snprintf(buf, size, "%.*f", decimals > 0 ? decimals : 0, x);
    if (!strchr(buf, '.')) strncat(buf, ".0", size - strlen(buf) - 1);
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

static void tt_print_int(int64_t x) { printf("%lld", (long long)x); }

static void tt_print_float(double x) {
    char buf[64];
    tt_format_float(buf, sizeof buf, x);
    fputs(buf, stdout);
}

static void tt_print_bool(bool x) { fputs(x ? "True" : "False", stdout); }

static void tt_print_str(tt_str *s) { fwrite(s->ptr, 1, (size_t)s->len, stdout); }

static void tt_repr_str(tt_str *s) {
    bool single = false, dbl = false;
    for (int64_t i = 0; i < s->len; i++) {
        single |= s->ptr[i] == '\'';
        dbl |= s->ptr[i] == '"';
    }
    char quote = single && !dbl ? '"' : '\'';
    putchar(quote);
    for (int64_t i = 0; i < s->len; i++) {
        unsigned char c = (unsigned char)s->ptr[i];
        if (c == '\\' || c == (unsigned char)quote) {
            putchar('\\');
            putchar(c);
        } else if (c == '\n') {
            fputs("\\n", stdout);
        } else if (c == '\r') {
            fputs("\\r", stdout);
        } else if (c == '\t') {
            fputs("\\t", stdout);
        } else if (c < 0x20 || c == 0x7f) {
            printf("\\x%02x", c);
        } else {
            putchar(c);
        }
    }
    putchar(quote);
}
