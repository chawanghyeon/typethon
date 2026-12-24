#ifndef TT_REGEX_BUILD_H
#define TT_REGEX_BUILD_H

#define TT_RB_MOST_WORDS 100000
#define TT_RB_MOST_COUNT ((int64_t)INT32_MAX - 1)

typedef struct {
    uint32_t low, high;
} tt_rb_span;

typedef struct {
    tt_rb_span *at;
    int64_t count, cap;
} tt_rb_spans;

typedef struct {
    int64_t loop, most, empty;
} tt_rb_loop;

typedef struct {
    tt_rp *p;
    int32_t *code;
    int64_t len, cap, bits, states, loops, depth;
    bool linear, tied, full;
    tt_rb_loop around[TT_RP_DEPTH + 2];
} tt_rb;

static void tt_rb_span_add(tt_rb_spans *s, int64_t low, int64_t high) {
    s->at = tt_rx_grow(s->at, &s->cap, s->count + 1, (int64_t)sizeof(tt_rb_span));
    s->at[s->count++] = (tt_rb_span){(uint32_t)low, (uint32_t)high};
}

static int tt_rb_by_start(const void *a, const void *b) {
    const tt_rb_span *x = a, *y = b;
    return (x->low > y->low) - (x->low < y->low);
}

static void tt_rb_join(tt_rb_spans *s) {
    int64_t kept = 0;
    if (s->count) qsort(s->at, (size_t)s->count, sizeof *s->at, tt_rb_by_start);
    for (int64_t k = 0; k < s->count; k++) {
        tt_rb_span next = s->at[k], *last = kept ? &s->at[kept - 1] : NULL;
        if (!last || next.low > last->high + 1) s->at[kept++] = next;
        else if (next.high > last->high) last->high = next.high;
    }
    s->count = kept;
}

static bool tt_rb_has_case(tt_rb_span r, bool ascii) {
    if (ascii) return (r.low <= 'Z' && r.high >= 'A') || (r.low <= 'z' && r.high >= 'a');
    int64_t n = TT_LEN(tt_rx_cased) / 2, k = tt_lower_bound(tt_rx_cased + 1, n, 2, r.low);
    return k < n && tt_rx_cased[2 * k] <= r.high;
}

static void tt_rb_add_cases(tt_rb_spans *s, tt_rb_span r, bool ascii) {
    int64_t n = TT_LEN(tt_rx_partners) / 2;
    for (uint32_t c = r.low; ascii && c <= r.high; c++)
        if (tt_isalpha((int)c)) tt_rb_span_add(s, c ^ 32, c ^ 32);
    for (int64_t k = ascii ? n : tt_lower_bound(tt_rx_partners, n, 2, r.low); k < n; k++) {
        uint32_t other = tt_rx_partners[2 * k + 1];
        if (tt_rx_partners[2 * k] > r.high) break;
        if (other < r.low || other > r.high) tt_rb_span_add(s, other, other);
    }
}

static bool tt_rb_fold(tt_rb_spans *s, bool ascii) {
    uint32_t limit = ascii ? 0x80 : TT_RX_CASED_LIMIT;
    tt_rb_spans folded = {0};
    int64_t given = s->count;
    bool cased = false;
    for (int64_t k = 0; k < given; k++) {
        tt_rb_span r = s->at[k];
        if (r.low >= limit) continue;
        if (r.high >= limit) r.high = limit - 1;
        cased = cased || tt_rb_has_case(r, ascii);
        tt_rb_span_add(&folded, r.low, r.high);
    }
    if (cased) {
        tt_rb_join(&folded);
        int64_t n = folded.count;
        for (int64_t k = 0; k < n; k++) tt_rb_add_cases(&folded, folded.at[k], ascii);
        tt_rb_join(&folded);
        for (int64_t k = 0; k < given; k++) {
            tt_rb_span r = s->at[k];
            if (r.high >= limit) tt_rb_span_add(&folded, r.low > limit ? r.low : limit, r.high);
        }
    }
    tt_free(cased ? s->at : folded.at);
    if (cased) *s = folded;
    return cased;
}

static void tt_rb_word(tt_rb *b, int64_t word) {
    b->code = tt_rx_grow(b->code, &b->cap, b->len + 1, (int64_t)sizeof(int32_t));
    b->code[b->len++] = (int32_t)word;
}

static void tt_rb_put(tt_rb *b, int64_t word) {
    if (b->len - b->bits < TT_RB_MOST_WORDS) tt_rb_word(b, word);
    else b->full = true;
}

static int64_t tt_rb_op(tt_rb *b, int32_t op) {
    int64_t at = b->len;
    tt_rb_put(b, op);
    return at;
}

static void tt_rb_set(tt_rb *b, int64_t at, int64_t word) {
    if (at < b->len) b->code[at] = (int32_t)word;
}

static void tt_rb_triple(tt_rb *b, int64_t first, int64_t second, int64_t third) {
    tt_rb_put(b, first);
    tt_rb_put(b, second);
    tt_rb_put(b, third);
}

static void tt_rb_refuse(tt_rb *b, const char *message) { tt_rp_stop(b->p, -1, message); }

static int64_t tt_rb_flags(int64_t flags, const tt_rp_node *group) {
    if (group->add & TT_RP_TYPES) flags &= ~(int64_t)TT_RP_TYPES;
    return (flags | group->add) & ~group->removed;
}

static int64_t tt_rb_remember(tt_rb *b) {
    int64_t at = b->len, states = 1;
    if (!b->linear) return at;
    tt_rb_triple(b, TT_RX_SEEN, b->states, b->depth);
    for (int64_t k = 0; k < b->depth; k++) {
        const tt_rb_loop *l = &b->around[k];
        tt_rb_triple(b, l->loop, l->most, l->empty);
        states *= (l->most + 1) * (1 + l->empty);
        if (states > INT32_MAX) states = (int64_t)INT32_MAX + 1;
    }
    b->states += states;
    if (b->states > INT32_MAX) b->full = true, b->states = INT32_MAX;
    return at;
}

static void tt_rb_items(tt_rb *b, tt_rp_seq s, int64_t flags);

static void tt_rb_class(tt_rb *b, const tt_rp_node *node, int64_t flags) {
    tt_rb_spans spans = {0};
    const tt_rp_node *nodes = b->p->nodes;
    bool ascii = flags & TT_RP_A, single = node->op != TT_RP_IN, folded = false;
    bool negated = single ? node->op == TT_RP_NOT_LITERAL : node->kind;
    int64_t categories = 0;
    if (single) tt_rb_span_add(&spans, node->low, node->low);
    TT_RP_EACH(k, b->p, node->body) {
        if (nodes[k].op == TT_RP_CATEGORY) categories++;
        else tt_rb_span_add(&spans, nodes[k].low, nodes[k].high);
    }
    if (flags & TT_RP_I) folded = tt_rb_fold(&spans, ascii);
    if (single && !folded && !negated) {
        tt_rb_op(b, TT_RX_CHAR);
        tt_rb_put(b, node->low);
    } else {
        tt_rb_triple(b, TT_RX_SET, negated, spans.count + categories);
        for (int k = TT_RX_BITS; k < TT_RX_ITEMS; k++, b->bits++) tt_rb_word(b, 0);
        for (int64_t k = 0; k < spans.count; k++) tt_rb_triple(b, 0, spans.at[k].low, spans.at[k].high);
        TT_RP_EACH(k, b->p, node->body)
            if (nodes[k].op == TT_RP_CATEGORY) tt_rb_triple(b, 1, nodes[k].low | (ascii ? 8 : 0), 0);
    }
    tt_free(spans.at);
}

static void tt_rb_anchor(tt_rb *b, int64_t anchor, int64_t flags) {
    bool lines = flags & TT_RP_M, ascii = flags & TT_RP_A;
    tt_rb_op(b, TT_RX_AT);
    switch (anchor) {
    case TT_RP_START: tt_rb_put(b, lines ? TT_RX_BEGIN_LINE : TT_RX_BEGIN); break;
    case TT_RP_START_TEXT: tt_rb_put(b, TT_RX_BEGIN); break;
    case TT_RP_STOP: tt_rb_put(b, lines ? TT_RX_END_LINE : TT_RX_END_NEWLINE); break;
    case TT_RP_STOP_TEXT: tt_rb_put(b, TT_RX_END_EXACT); break;
    case TT_RP_EDGE: tt_rb_put(b, ascii ? TT_RX_BOUNDARY_ASCII : TT_RX_BOUNDARY); break;
    default: tt_rb_put(b, ascii ? TT_RX_NOT_BOUNDARY_ASCII : TT_RX_NOT_BOUNDARY);
    }
}

static void tt_rb_group(tt_rb *b, const tt_rp_node *node, int64_t flags) {
    int64_t mark = 2 * node->low;
    if (mark) tt_rb_op(b, TT_RX_MARK), tt_rb_put(b, mark);
    tt_rb_items(b, node->body, tt_rb_flags(flags, node));
    if (mark) tt_rb_op(b, TT_RX_MARK), tt_rb_put(b, mark + 1);
}

static void tt_rb_branch(tt_rb *b, const tt_rp_node *node, int64_t flags) {
    const tt_rp_node *nodes = b->p->nodes;
    int64_t jump = 0;
    tt_rb_remember(b);
    TT_RP_EACH(k, b->p, node->body) {
        int64_t split = b->len;
        if (nodes[k].next) tt_rb_triple(b, TT_RX_SPLIT, split + 3, 0);
        tt_rb_items(b, nodes[k].body, flags);
        if (!nodes[k].next) break;
        int64_t end = tt_rb_op(b, TT_RX_JMP);
        tt_rb_put(b, jump);
        tt_rb_set(b, split + 2, b->len);
        jump = end;
    }
    while (jump && !b->full) {
        int64_t before = b->code[jump + 1];
        tt_rb_set(b, jump + 1, b->len);
        jump = before;
    }
}

static const tt_rp_node *tt_rb_unit(const tt_rb *b, tt_rp_seq s, int64_t *flags) {
    if (s.count != 1) return NULL;
    const tt_rp_node *node = &b->p->nodes[s.first];
    switch (node->op) {
    case TT_RP_LITERAL:
    case TT_RP_NOT_LITERAL:
    case TT_RP_ANY:
    case TT_RP_IN: return node;
    case TT_RP_GROUP:
        if (node->low) return NULL;
        *flags = tt_rb_flags(*flags, node);
        return tt_rb_unit(b, node->body, flags);
    default: return NULL;
    }
}

static void tt_rb_node(tt_rb *b, const tt_rp_node *node, int64_t flags);

static void tt_rb_counted(tt_rb *b, const tt_rp_node *node, int64_t flags, bool greedy) {
    int64_t low = node->low, high = node->high, inner = flags;
    const tt_rp_node *unit = b->linear ? NULL : tt_rb_unit(b, node->body, &inner);
    if (unit) {
        int64_t at = tt_rb_op(b, greedy ? TT_RX_REP1_MAX : TT_RX_REP1_MIN);
        tt_rb_triple(b, low, high, 0);
        tt_rb_node(b, unit, inner);
        tt_rb_set(b, at + 3, b->len - at - 4);
        return;
    }
    int64_t loop = b->loops++, start = tt_rb_op(b, TT_RX_REPEAT);
    bool empty = tt_rp_measure(b->p, node->body).low == 0;
    tt_rb_triple(b, loop, low, high);
    tt_rb_put(b, 0);
    b->around[b->depth++] = (tt_rb_loop){loop, high < 0 ? low : high, empty};
    tt_rb_items(b, node->body, flags);
    int64_t end = tt_rb_remember(b);
    tt_rb_set(b, start + 4, end);
    b->depth--;
    tt_rb_op(b, greedy ? TT_RX_MAX_UNTIL : TT_RX_MIN_UNTIL);
    tt_rb_triple(b, loop, low, high);
    tt_rb_put(b, start + 5);
}

static void tt_rb_repeat(tt_rb *b, const tt_rp_node *node, int64_t flags) {
    bool owned = node->kind == TT_RP_POSSESSIVE;
    if (node->low > TT_RB_MOST_COUNT || node->high > TT_RB_MOST_COUNT)
        tt_rb_refuse(b, "a repetition of more than 2147483646 is not supported");
    if (owned) b->tied = true, tt_rb_op(b, TT_RX_ATOMIC);
    tt_rb_counted(b, node, flags, node->kind != TT_RP_LAZY);
    if (owned) tt_rb_op(b, TT_RX_END);
}

static void tt_rb_look(tt_rb *b, const tt_rp_node *node, int64_t flags) {
    tt_rp_width w = {0, 0};
    if (node->low) w = tt_rp_measure(b->p, node->body);
    if (w.low > INT32_MAX) tt_rb_refuse(b, "looks too much behind");
    if (w.low != w.high) tt_rb_refuse(b, "look-behind requires fixed-width pattern");
    int64_t at = tt_rb_op(b, TT_RX_ASSERT);
    tt_rb_triple(b, node->kind, w.low, 0);
    tt_rb_items(b, node->body, flags);
    tt_rb_op(b, TT_RX_END);
    tt_rb_set(b, at + 3, b->len);
}

static void tt_rb_conditional(tt_rb *b, const tt_rp_node *node, int64_t flags) {
    int64_t at = tt_rb_op(b, TT_RX_COND), jump = 0;
    tt_rb_put(b, node->low);
    tt_rb_put(b, 0);
    tt_rb_items(b, node->body, flags);
    if (node->kind) {
        jump = tt_rb_op(b, TT_RX_JMP);
        tt_rb_put(b, 0);
    }
    tt_rb_set(b, at + 2, b->len);
    if (!node->kind) return;
    tt_rb_items(b, node->other, flags);
    tt_rb_set(b, jump + 1, b->len);
}

static void tt_rb_node(tt_rb *b, const tt_rp_node *node, int64_t flags) {
    b->tied = b->tied || node->op == TT_RP_GROUPREF || node->op >= TT_RP_ATOMIC;
    switch (node->op) {
    case TT_RP_ANY: tt_rb_op(b, flags & TT_RP_S ? TT_RX_ANY_ALL : TT_RX_ANY); break;
    case TT_RP_AT: tt_rb_anchor(b, node->low, flags); break;
    case TT_RP_GROUPREF:
        if (flags & TT_RP_I) tt_rb_refuse(b, "a back reference with IGNORECASE is not supported");
        tt_rb_op(b, TT_RX_BACKREF);
        tt_rb_put(b, node->low);
        break;
    case TT_RP_FAILURE: tt_rb_op(b, TT_RX_FAIL); break;
    case TT_RP_BRANCH: tt_rb_branch(b, node, flags); break;
    case TT_RP_REPEAT: tt_rb_repeat(b, node, flags); break;
    case TT_RP_GROUP: tt_rb_group(b, node, flags); break;
    case TT_RP_ATOMIC:
        tt_rb_op(b, TT_RX_ATOMIC);
        tt_rb_items(b, node->body, flags);
        tt_rb_op(b, TT_RX_END);
        break;
    case TT_RP_LOOK: tt_rb_look(b, node, flags); break;
    case TT_RP_COND: tt_rb_conditional(b, node, flags); break;
    default: tt_rb_class(b, node, flags);
    }
}

static void tt_rb_items(tt_rb *b, tt_rp_seq s, int64_t flags) {
    TT_RP_EACH(k, b->p, s) {
        if (b->full || b->p->failed) return;
        tt_rb_node(b, &b->p->nodes[k], flags);
    }
}

static void tt_rb_run(tt_rb *b, tt_rp_seq parsed) {
    for (int k = 0; k < TT_RX_HEAD; k++) tt_rb_put(b, 0);
    tt_rb_items(b, parsed, b->p->flags);
    tt_rb_word(b, TT_RX_MATCH);
    int32_t boundary = TT_PYTHON >= 314 ? TT_RX_EMPTY_BOUNDARY : 0;
    int32_t head[] = {(int32_t)b->len, (int32_t)(2 * b->p->ngroups), (int32_t)b->loops, boundary, 0};
    head[4] = (int32_t)((b->states + 7) / 8);
    memcpy(b->code, head, sizeof head);
}

static tt_bytes tt_rb_refusal(const tt_rp *p) {
    int32_t head[] = {0, (int32_t)p->where};
    int64_t held = (int64_t)p->why.len, size = tt_size(sizeof head, held, 1);
    tt_bytes r = tt_str_alloc(size, size);
    memcpy(r.ptr, head, sizeof head);
    memcpy(r.ptr + sizeof head, p->why.ptr, p->why.len);
    return r;
}

static void tt_rb_names(const tt_rp *p, int32_t *out) {
    int64_t chars = 0, at = 0;
    for (int64_t g = 0; g < p->ngroups; g++) {
        tt_rp_name name = p->groups[g].name;
        out[2 * g] = out[2 * g + 1] = 0;
        if (name.to == name.from) continue;
        at = tt_rp_bytes(p, at, name.from - chars), chars = name.from;
        out[2 * g] = (int32_t)at;
        out[2 * g + 1] = (int32_t)(tt_rp_bytes(p, at, name.to - name.from) - at);
    }
}

static tt_bytes tt_rb_packed(const tt_rb *fast, const tt_rb *linear, int64_t bytes) {
    const tt_rp *p = fast->p;
    int32_t head[] = {1, (int32_t)fast->len, (int32_t)linear->len, (int32_t)p->flags, (int32_t)p->ngroups - 1};
    int64_t names = TT_RX_MADE + fast->len + linear->len, words = names + 2 * p->ngroups;
    int64_t each = sizeof(int32_t), size = tt_size(bytes, words, each);
    tt_bytes made = tt_str_alloc(size, size);
    int32_t *out = (int32_t *)(void *)made.ptr;
    memcpy(out, head, sizeof head);
    memcpy(out + TT_RX_MADE, fast->code, (size_t)(fast->len * each));
    if (linear->len) memcpy(out + TT_RX_MADE + fast->len, linear->code, (size_t)(linear->len * each));
    tt_rb_names(p, out + names);
    tt_put((char *)(out + words), 0, p->text, bytes);
    return made;
}

static tt_bytes tt_rx_compile(tt_str *text, int64_t flags, int line) {
    tt_rp p = {.text = text->ptr, .flags = flags, .behind = -1, .where = -1};
    tt_rb fast = {.p = &p}, linear = {.p = &p, .linear = true};
    tt_rp_seq parsed = tt_rp_parse(&p, text->len);
    if (!p.failed) tt_rb_run(&fast, parsed);
    if (fast.full || fast.len - fast.bits > TT_RB_MOST_WORDS) tt_rb_refuse(&fast, "a pattern this large is not supported");
    if (!p.failed && !fast.tied) tt_rb_run(&linear, parsed);
    if (linear.full || linear.states == 0) linear.len = 0;
    tt_bytes made = p.raises ? tt_no_str() : p.failed ? tt_rb_refusal(&p) : tt_rb_packed(&fast, &linear, text->len);
    if (p.raises) tt_raise_str(p.error, tt_str_view(p.why.ptr, (int64_t)p.why.len), line);
    tt_free(fast.code);
    tt_free(linear.code);
    tt_rp_release(&p);
    return made;
}

static tt_str tt_rx_problem(tt_bytes *made, int line) {
    const int32_t *words = tt_rx_made_words(made);
    int64_t head = 2 * (int64_t)sizeof(int32_t);
    (void)line;
    return words[0] ? tt_no_str() : tt_str_new(made->ptr + head, made->len - head);
}

static int64_t tt_rx_place(tt_bytes *made, int line) {
    (void)line;
    return tt_rx_made_words(made)[1];
}

#endif
