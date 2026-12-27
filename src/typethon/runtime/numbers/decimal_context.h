#include <pthread.h>

typedef struct {
    tt_dec_setting *held;
} tt_decimal_context;

static pthread_key_t tt_dec_thread;

static void tt_dec_release(tt_dec_setting *s) {
    if (--s->refs == 0) free(s);
}

static void tt_dec_left(void *setting) { tt_dec_release(setting); }

static void tt_dec_threads(void) {
    if (pthread_key_create(&tt_dec_thread, tt_dec_left) != 0) tt_out_of_memory();
}

static void tt_dec_use(tt_dec_setting *s) {
    static pthread_once_t once = PTHREAD_ONCE_INIT;
    pthread_once(&once, tt_dec_threads);
    if (pthread_setspecific(tt_dec_thread, s) != 0) tt_out_of_memory();
    if (tt_dec_now) tt_dec_release(tt_dec_now);
    tt_dec_now = s;
}

static tt_dec_setting *tt_dec_made(int64_t prec, int mode) {
    tt_dec_setting *s = malloc(sizeof *s);
    if (!s) tt_out_of_memory();
    *s = (tt_dec_setting){1, prec, mode};
    return s;
}

static tt_decimal_context tt_copy_decimal_context(tt_decimal_context *c) {
    if (c->held) c->held->refs++;
    return *c;
}

static void tt_drop_decimal_context(tt_decimal_context *c) {
    tt_dec_setting *s = c->held;
    c->held = NULL;
    if (s) tt_dec_release(s);
}

static void tt_decctx_set_prec(tt_decimal_context *c, int64_t prec, int line) {
    if (prec < 1 || prec > TT_DEC_LIMIT) tt_raise(TT_VALUE_ERROR, "valid range for prec is [1, MAX_PREC]", line);
    else c->held->prec = prec;
}

static void tt_decctx_set_rounding(tt_decimal_context *c, tt_str *rounding, int line) {
    int mode = tt_dec_code(rounding, line);
    if (mode >= 0) c->held->mode = mode;
}

static tt_decimal_context tt_decctx_new(int64_t prec, tt_str *rounding, int line) {
    int mode = tt_dec_code(rounding, line);
    return (tt_decimal_context){mode < 0 ? NULL : tt_dec_made(prec, mode)};
}

static tt_decimal_context tt_decctx_now(int line) {
    if (!tt_dec_now) tt_dec_use(tt_dec_made(TT_DEC_PLACES, 0));
    tt_dec_now->refs++;
    return (tt_decimal_context){tt_dec_now};
}

static void tt_decctx_use(tt_decimal_context *c, int line) {
    c->held->refs++;
    tt_dec_use(c->held);
}

static int64_t tt_decctx_prec(tt_decimal_context *c, int line) { return c->held->prec; }

static tt_str tt_decctx_rounding(tt_decimal_context *c, int line) {
    const char *mode = tt_dec_modes[c->held->mode];
    return tt_fixed_str(mode);
}

static tt_Decimal tt_decctx_fixed(tt_Decimal *a, int line) {
    if (a->kind >= TT_DEC_NAN && tt_dec_ndigits(a) > TT_DEC_PREC) {
        tt_dec_syntax(line);
        return (tt_Decimal){0};
    }
    if (a->kind != TT_DEC_FINITE) return tt_copy_Decimal(a);
    tt_dw w;
    tt_dw_init(&w);
    tt_dw_load(&w, a);
    return tt_dec_finish(&w, line);
}
