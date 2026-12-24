#define TT_CONTEXT_COPY() tt_ctx_inherited()
#define TT_CONTEXT_SWAP(context) tt_ctx_swap(context)
#define TT_CONTEXT_DROP(context) tt_ctx_release(context)

typedef struct {
    int64_t refs;
    void (*drop)(void *);
    _Alignas(max_align_t) char held[];
} tt_ctx_value;

typedef struct {
    int64_t refs, len;
    bool entered;
    tt_ctx_value **values;
} tt_ctx;

typedef struct {
    int64_t refs, number;
    bool used;
    tt_ctx *made_in;
    tt_ctx_value *before;
} tt_ctx_change;

typedef struct {
    tt_ctx *obj;
} tt_context;

typedef struct {
    tt_ctx_change *obj;
} tt_contexttoken;

enum { TT_CTX_RESET, TT_CTX_USED, TT_CTX_OTHER_VARIABLE, TT_CTX_OTHER_CONTEXT };

static tt_ctx *tt_ctx_now;
static int64_t tt_ctx_variables;

static void tt_ctx_value_release(tt_ctx_value *v) {
    if (!v || --v->refs > 0) return;
    if (v->drop) v->drop(v->held);
    tt_free(v);
}

static void tt_ctx_release(tt_ctx *c) {
    if (!c || --c->refs > 0) return;
    for (int64_t i = 0; i < c->len; i++) tt_ctx_value_release(c->values[i]);
    tt_free(c->values);
    tt_free(c);
}

static void tt_ctx_close(void) {
    tt_ctx_release(tt_ctx_now);
    tt_ctx_now = NULL;
}

static tt_ctx *tt_ctx_new(tt_ctx *from) {
    int64_t len = from ? from->len : 0;
    tt_ctx *made = tt_alloc(sizeof(tt_ctx));
    *made = (tt_ctx){.refs = 1, .len = len};
    if (len) made->values = tt_alloc((size_t)tt_size(0, len, sizeof(tt_ctx_value *)));
    for (int64_t i = 0; i < len; i++) {
        made->values[i] = from->values[i];
        if (made->values[i]) made->values[i]->refs++;
    }
    return made;
}

static tt_ctx *tt_ctx_inherited(void) { return tt_ctx_now ? tt_ctx_new(tt_ctx_now) : NULL; }

static tt_ctx *tt_ctx_swap(tt_ctx *entered) {
    tt_ctx *outer = tt_ctx_now;
    tt_ctx_now = entered;
    return outer;
}

static tt_ctx_value *tt_ctx_find(int64_t number) {
    return tt_ctx_now && number < tt_ctx_now->len ? tt_ctx_now->values[number] : NULL;
}

static void tt_ctx_put(int64_t number, tt_ctx_value *v) {
    tt_ctx *c = tt_ctx_now;
    if (number >= c->len) {
        c->values = tt_realloc(c->values, (size_t)tt_size(0, number + 1, sizeof(tt_ctx_value *)));
        while (c->len <= number) c->values[c->len++] = NULL;
    }
    c->values[number] = v;
}

static tt_ctx_value *tt_ctx_box(size_t size, void (*drop)(void *)) {
    tt_ctx_value *v = tt_alloc((size_t)tt_size(sizeof(tt_ctx_value), 1, (int64_t)size));
    v->refs = 1;
    v->drop = drop;
    return v;
}

static tt_contexttoken tt_ctx_set(int64_t number, tt_ctx_value *v) {
    if (!tt_ctx_now) {
        tt_ctx_now = tt_ctx_new(NULL);
        tt_on_exit(tt_ctx_close);
    }
    tt_ctx_change *t = tt_alloc(sizeof(tt_ctx_change));
    *t = (tt_ctx_change){.refs = 1, .number = number, .made_in = tt_ctx_now, .before = tt_ctx_find(number)};
    tt_ctx_now->refs++;
    tt_ctx_put(number, v);
    return (tt_contexttoken){t};
}

static tt_contexttoken tt_copy_contexttoken(tt_contexttoken *t) {
    if (t->obj) t->obj->refs++;
    return *t;
}

static void tt_drop_contexttoken(tt_contexttoken *t) {
    tt_ctx_change *change = t->obj;
    t->obj = NULL;
    if (!change || --change->refs > 0) return;
    tt_ctx_value_release(change->before);
    tt_ctx_release(change->made_in);
    tt_free(change);
}

static tt_context tt_copy_context(tt_context *c) {
    if (c->obj) c->obj->refs++;
    return *c;
}

static void tt_drop_context(tt_context *c) {
    tt_ctx *obj = c->obj;
    c->obj = NULL;
    tt_ctx_release(obj);
}

static int64_t tt_context_number(int line) { return tt_ctx_variables++; }

static bool tt_context_has(int64_t number, int line) { return tt_ctx_find(number) != NULL; }

static int64_t tt_context_reset(int64_t number, tt_contexttoken *token, int line) {
    tt_ctx_change *t = token->obj;
    if (t->used) return TT_CTX_USED;
    if (t->number != number) return TT_CTX_OTHER_VARIABLE;
    if (t->made_in != tt_ctx_now) return TT_CTX_OTHER_CONTEXT;
    tt_ctx_value *gone = tt_ctx_find(number);
    tt_ctx_put(number, t->before);
    t->before = NULL;
    t->used = true;
    tt_ctx_value_release(gone);
    return TT_CTX_RESET;
}

static tt_context tt_context_empty(int line) { return (tt_context){tt_ctx_new(NULL)}; }

static tt_context tt_context_current(int line) { return (tt_context){tt_ctx_new(tt_ctx_now)}; }

static tt_context tt_context_duplicate(tt_context *c, int line) { return (tt_context){tt_ctx_new(c->obj)}; }

static bool tt_context_entered(tt_context *c, int line) { return c->obj->entered; }

static tt_context tt_context_enter(tt_context *c, int line) {
    c->obj->entered = true;
    c->obj->refs++;
    return (tt_context){tt_ctx_swap(c->obj)};
}

static void tt_context_leave(tt_context *c, tt_context *outer, int line) {
    c->obj->entered = false;
    tt_ctx_release(tt_ctx_swap(outer->obj));
    outer->obj = NULL;
}
