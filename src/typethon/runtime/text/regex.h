#ifndef TT_REGEX_H
#define TT_REGEX_H

typedef bool (*tt_re_unicode)(int category, uint32_t c);

enum {
    TT_RX_MATCH, TT_RX_CHAR, TT_RX_ANY, TT_RX_ANY_ALL, TT_RX_SET, TT_RX_SPLIT, TT_RX_JMP, TT_RX_AT, TT_RX_MARK,
    TT_RX_REPEAT, TT_RX_MAX_UNTIL, TT_RX_MIN_UNTIL, TT_RX_REP1_MAX, TT_RX_REP1_MIN, TT_RX_BACKREF, TT_RX_COND,
    TT_RX_ASSERT, TT_RX_ATOMIC, TT_RX_END, TT_RX_FAIL, TT_RX_SEEN
};
enum {
    TT_RX_BEGIN, TT_RX_END_EXACT, TT_RX_END_NEWLINE, TT_RX_BEGIN_LINE, TT_RX_END_LINE, TT_RX_BOUNDARY,
    TT_RX_NOT_BOUNDARY, TT_RX_BOUNDARY_ASCII, TT_RX_NOT_BOUNDARY_ASCII
};
enum { TT_RX_ALT, TT_RX_GREEDY, TT_RX_LAZY, TT_RX_MINUNTIL, TT_RX_ATOMIC_BARRIER, TT_RX_LOOK, TT_RX_NOT };
enum { TT_RX_HEAD = 5, TT_RX_EMPTY_BOUNDARY = 1 };
enum { TT_RX_FULL = -1, TT_RX_SLOW = -2 };
#define TT_RX_MAX_FRAMES ((int64_t)1 << 22)
#define TT_RX_MAX_UNDO ((int64_t)1 << 23)
#define TT_RX_MAX_SEEN ((int64_t)1 << 28)
#define TT_RX_FREE_STEPS 4096

typedef struct {
    const int32_t *code, *linear;
    tt_re_unicode more;
    const char *pattern;
    int64_t pattern_len, groups, flags;
    const char *const *names;
} tt_rx_prog;

typedef struct {
    int32_t kind, pc;
    int64_t pos, trail, aux;
} tt_rx_frame;

typedef struct {
    int64_t slot, old;
} tt_rx_undo;

typedef struct {
    const int32_t *code, *linear;
    tt_re_unicode more;
    const uint32_t *in;
    int64_t n, nslots, barrier, left;
    int64_t *slots;
    tt_rx_frame *fr;
    int64_t nfr, capfr;
    tt_rx_undo *un;
    int64_t nun, capun;
    uint8_t *seen;
} tt_rx;

static bool tt_rx_category(int cat, uint32_t c, tt_re_unicode more) {
    int base = cat & 6;
    bool in;
    if (c >= 0x80) in = !(cat & 8) && more && more(base, c);
    else if (base == 0) in = c >= '0' && c <= '9';
    else if (base == 2) in = c == ' ' || (c >= 9 && c <= 13) || (c >= 28 && c <= 31 && !(cat & 24));
    else in = (c >= '0' && c <= '9') || ((c | 32) >= 'a' && (c | 32) <= 'z') || c == '_';
    return (cat & 1) ? !in : in;
}

static bool tt_rx_in_set(const int32_t *s, uint32_t c, tt_re_unicode more) {
    bool hit = false;
    for (int32_t k = 0; k < s[1] && !hit; k++) {
        const int32_t *item = s + 2 + 3 * k;
        hit = item[0] == 0 ? c >= (uint32_t)item[1] && c <= (uint32_t)item[2] : tt_rx_category(item[1], c, more);
    }
    return hit != (s[0] != 0);
}

static bool tt_rx_one(const int32_t *item, uint32_t c, tt_re_unicode more) {
    switch (item[0]) {
    case TT_RX_CHAR: return c == (uint32_t)item[1];
    case TT_RX_ANY: return c != '\n';
    case TT_RX_ANY_ALL: return true;
    default: return tt_rx_in_set(item + 1, c, more);
    }
}

static int64_t tt_rx_words(const int32_t *item) {
    return item[0] == TT_RX_CHAR ? 2 : item[0] == TT_RX_SET ? 3 + 3 * (int64_t)item[2] : 1;
}

static bool tt_rx_is_word(const tt_rx *m, int64_t i, bool ascii) {
    return tt_rx_category(4 | (ascii ? 8 : 0), m->in[i], m->more);
}

static bool tt_rx_at(const tt_rx *m, int kind, int64_t pos) {
    int64_t n = m->n;
    switch (kind) {
    case TT_RX_BEGIN: return pos == 0;
    case TT_RX_END_EXACT: return pos == n;
    case TT_RX_END_NEWLINE: return pos == n || (pos + 1 == n && m->in[pos] == '\n');
    case TT_RX_BEGIN_LINE: return pos == 0 || m->in[pos - 1] == '\n';
    case TT_RX_END_LINE: return pos == n || m->in[pos] == '\n';
    default: break;
    }
    bool ascii = kind >= TT_RX_BOUNDARY_ASCII, plain = kind == TT_RX_BOUNDARY || kind == TT_RX_BOUNDARY_ASCII;
    if (n == 0) return !plain && (m->code[3] & TT_RX_EMPTY_BOUNDARY);
    bool before = pos > 0 && tt_rx_is_word(m, pos - 1, ascii), after = pos < n && tt_rx_is_word(m, pos, ascii);
    return plain ? before != after : before == after;
}

static void *tt_rx_grow(void *p, int64_t *cap, int64_t need, int64_t each) {
    if (need <= *cap) return p;
    int64_t bigger = tt_grown(*cap, need, 64);
    *cap = bigger;
    return tt_realloc(p, (size_t)tt_size(0, bigger, each));
}

static void tt_rx_push(tt_rx *m, int kind, int64_t pc, int64_t pos, int64_t aux) {
    m->fr = tt_rx_grow(m->fr, &m->capfr, m->nfr + 1, (int64_t)sizeof(tt_rx_frame));
    m->fr[m->nfr++] = (tt_rx_frame){kind, (int32_t)pc, pos, m->nun, aux};
}

static void tt_rx_set(tt_rx *m, int64_t slot, int64_t value) {
    m->un = tt_rx_grow(m->un, &m->capun, m->nun + 1, (int64_t)sizeof(tt_rx_undo));
    m->un[m->nun++] = (tt_rx_undo){slot, m->slots[slot]};
    m->slots[slot] = value;
}

static void tt_rx_undo_to(tt_rx *m, int64_t to) {
    while (m->nun > to) {
        tt_rx_undo u = m->un[--m->nun];
        m->slots[u.slot] = u.old;
    }
}

static int64_t tt_rx_loop(const tt_rx *m, int32_t loop) { return m->nslots + 1 + 2 * (int64_t)loop; }

static bool tt_rx_retry(tt_rx *m, int64_t *pc, int64_t *pos) {
    while (m->nfr > 0) {
        tt_rx_frame *f = &m->fr[m->nfr - 1];
        const int32_t *op = m->code + f->pc;
        tt_rx_undo_to(m, f->trail);
        switch (f->kind) {
        case TT_RX_ALT:
            *pc = f->pc, *pos = f->pos, m->nfr--;
            return true;
        case TT_RX_GREEDY:
            *pc = f->pc, *pos = f->pos - 1;
            if (*pos <= f->aux) m->nfr--;
            else f->pos = *pos;
            return true;
        case TT_RX_LAZY:
            if (f->pos >= m->n || !tt_rx_one(op + 4, m->in[f->pos], m->more)) {
                m->nfr--;
                break;
            }
            *pc = f->pc + 4 + op[3], *pos = f->pos + 1;
            if (f->aux > 0 && --f->aux == 0) m->nfr--;
            else f->pos = *pos;
            return true;
        case TT_RX_MINUNTIL: {
            int64_t count = f->aux, at = tt_rx_loop(m, op[1]), here = f->pos;
            m->nfr--;
            if ((op[3] >= 0 && count >= op[3]) || here == m->slots[at + 1]) break;
            tt_rx_set(m, at, count);
            tt_rx_set(m, at + 1, here);
            *pc = op[4], *pos = here;
            return true;
        }
        case TT_RX_NOT:
            *pc = f->pc, *pos = f->pos, m->barrier = f->aux, m->nfr--;
            return true;
        default:
            m->barrier = f->aux, m->nfr--;
            break;
        }
    }
    return false;
}

static bool tt_rx_leave(tt_rx *m, int64_t *pc, int64_t *pos) {
    tt_rx_frame f = m->fr[m->barrier];
    m->nfr = m->barrier, m->barrier = f.aux;
    if (f.kind == TT_RX_NOT) {
        tt_rx_undo_to(m, f.trail);
        return false;
    }
    if (f.kind == TT_RX_LOOK) *pos = f.pos;
    *pc += 1;
    return true;
}

static bool tt_rx_group_text(const tt_rx *m, int32_t g, int64_t *at) {
    int64_t s = m->slots[2 * (int64_t)g], e = m->slots[2 * (int64_t)g + 1];
    if (s < 0 || e < s) return false;
    *at = s;
    return true;
}

static bool tt_rx_backref(const tt_rx *m, int32_t g, int64_t *pos) {
    int64_t s;
    if (!tt_rx_group_text(m, g, &s)) return false;
    int64_t len = m->slots[2 * (int64_t)g + 1] - s;
    if (*pos + len > m->n || memcmp(m->in + s, m->in + *pos, (size_t)len * sizeof(uint32_t)) != 0) return false;
    *pos += len;
    return true;
}

static bool tt_rx_look(tt_rx *m, const int32_t *op, int64_t *pc, int64_t *pos) {
    bool negated = op[1];
    int64_t back = op[2];
    if (*pos < back) {
        *pc = op[3];
        return negated;
    }
    tt_rx_push(m, negated ? TT_RX_NOT : TT_RX_LOOK, op[3], *pos, m->barrier);
    m->barrier = m->nfr - 1;
    *pos -= back;
    *pc += 4;
    return true;
}

static bool tt_rx_repeat_one(tt_rx *m, const int32_t *op, int64_t *pc, int64_t *pos) {
    int64_t low = op[1], high = op[2], len = op[3], room = m->n - *pos, count = 0;
    const int32_t *item = op + 4;
    if (op[0] == TT_RX_REP1_MIN) {
        if (low > room) return false;
        while (count < low && tt_rx_one(item, m->in[*pos + count], m->more)) count++;
        if (count < low) return false;
        if (high < 0 || high > low) tt_rx_push(m, TT_RX_LAZY, *pc, *pos + low, high < 0 ? -1 : high - low);
    } else {
        int64_t most = high < 0 || high > room ? room : high;
        while (count < most && tt_rx_one(item, m->in[*pos + count], m->more)) count++;
        if (count < low) return false;
        if (count > low) tt_rx_push(m, TT_RX_GREEDY, *pc + 4 + len, *pos + count, *pos + low);
    }
    *pos += count, *pc += 4 + len;
    return true;
}

static bool tt_rx_until(tt_rx *m, const int32_t *op, int64_t *pc, int64_t pos) {
    int64_t at = tt_rx_loop(m, op[1]), count = m->slots[at] + 1, low = op[2], high = op[3];
    if (count < low) {
        tt_rx_set(m, at, count);
        *pc = op[4];
        return true;
    }
    bool again = (high < 0 || count < high) && pos != m->slots[at + 1];
    if (op[0] == TT_RX_MIN_UNTIL) {
        tt_rx_push(m, TT_RX_MINUNTIL, *pc, pos, count);
        *pc += 5;
    } else if (again) {
        tt_rx_push(m, TT_RX_ALT, *pc + 5, pos, 0);
        tt_rx_set(m, at, count);
        tt_rx_set(m, at + 1, pos);
        *pc = op[4];
    } else {
        *pc += 5;
    }
    return true;
}

static bool tt_rx_mark(tt_rx *m, int32_t slot, int64_t pos) {
    tt_rx_set(m, slot, pos);
    if (slot & 1) tt_rx_set(m, m->nslots, slot / 2);
    return true;
}

static bool tt_rx_unseen(tt_rx *m, const int32_t *op, int64_t *pc, int64_t pos) {
    int64_t state = 0;
    for (int32_t k = 0; k < op[2]; k++) {
        const int32_t *around = op + 3 + 3 * k;
        int64_t at = tt_rx_loop(m, around[0]), most = around[1], count = m->slots[at] + 1;
        state = state * (most + 1) + (count < most ? count : most);
        if (around[2]) state = 2 * state + (m->slots[at + 1] == pos);
    }
    state += op[1];
    uint8_t *held = m->seen + pos * m->code[4] + (state >> 3);
    uint8_t bit = (uint8_t)(1u << (state & 7));
    bool unseen = !(*held & bit);
    *held |= bit;
    *pc += 3 + 3 * (int64_t)op[2];
    return unseen;
}

static void tt_rx_forget(tt_rx *m, int64_t pos) {
    if (m->seen) memset(m->seen + pos * m->code[4], 0, (size_t)m->code[4]);
}

static bool tt_rx_step(tt_rx *m, int64_t *pc, int64_t *pos) {
    const int32_t *op = m->code + *pc;
    bool single = *pos < m->n && op[0] >= TT_RX_CHAR && op[0] <= TT_RX_SET;
    switch (op[0]) {
    case TT_RX_CHAR:
    case TT_RX_ANY:
    case TT_RX_ANY_ALL:
    case TT_RX_SET:
        if (!single || !tt_rx_one(op, m->in[*pos], m->more)) return false;
        *pos += 1, *pc += tt_rx_words(op);
        return true;
    case TT_RX_SPLIT:
        tt_rx_push(m, TT_RX_ALT, op[2], *pos, 0);
        *pc = op[1];
        return true;
    case TT_RX_JMP: *pc = op[1]; return true;
    case TT_RX_AT: *pc += 2; return tt_rx_at(m, op[1], *pos);
    case TT_RX_MARK: *pc += 2; return tt_rx_mark(m, op[1], *pos);
    case TT_RX_REPEAT:
        tt_rx_set(m, tt_rx_loop(m, op[1]), -1);
        tt_rx_set(m, tt_rx_loop(m, op[1]) + 1, -1);
        *pc = op[4];
        return true;
    case TT_RX_MAX_UNTIL:
    case TT_RX_MIN_UNTIL: return tt_rx_until(m, op, pc, *pos);
    case TT_RX_REP1_MAX:
    case TT_RX_REP1_MIN: return tt_rx_repeat_one(m, op, pc, pos);
    case TT_RX_BACKREF: *pc += 2; return tt_rx_backref(m, op[1], pos);
    case TT_RX_COND: *pc = tt_rx_group_text(m, op[1], &(int64_t){0}) ? *pc + 3 : op[2]; return true;
    case TT_RX_ASSERT: return tt_rx_look(m, op, pc, pos);
    case TT_RX_ATOMIC:
        tt_rx_push(m, TT_RX_ATOMIC_BARRIER, *pc, *pos, m->barrier);
        m->barrier = m->nfr - 1, *pc += 1;
        return true;
    case TT_RX_END: return tt_rx_leave(m, pc, pos);
    case TT_RX_SEEN: return tt_rx_unseen(m, op, pc, *pos);
    default: return false;
    }
}

static int tt_rx_run(tt_rx *m, int64_t start, bool must, bool all) {
    int64_t pc = TT_RX_HEAD, pos = start, vars = m->nslots + 1 + 2 * (int64_t)m->code[2];
    m->nfr = 0, m->nun = 0, m->barrier = -1;
    for (int64_t k = 0; k < vars; k++) m->slots[k] = -1;
    for (;;) {
        bool ok = false;
        if (m->nfr > TT_RX_MAX_FRAMES || m->nun > TT_RX_MAX_UNDO) return TT_RX_FULL;
        if (m->linear && m->left-- <= 0) return TT_RX_SLOW;
        if (m->code[pc] == TT_RX_MATCH) {
            if (!(all && pos != m->n) && !(must && pos == start)) {
                m->slots[0] = start, m->slots[1] = pos;
                return 1;
            }
        } else {
            ok = tt_rx_step(m, &pc, &pos);
        }
        if (!ok && !tt_rx_retry(m, &pc, &pos)) return 0;
    }
}

static int64_t *tt_rx_slots(int64_t *old, const int32_t *code) {
    int64_t vars = tt_size(code[1] + 1, code[2], 2);
    return tt_realloc(old, (size_t)tt_size(0, vars, (int64_t)sizeof(int64_t)));
}

static void tt_rx_open(tt_rx *m, const tt_rx_prog *p, const uint32_t *in, int64_t n) {
    *m = (tt_rx){.code = p->code, .linear = p->linear, .more = p->more, .in = in, .n = n, .nslots = p->code[1]};
    m->left = TT_RX_FREE_STEPS + p->code[0] * (n + 1);
    m->slots = tt_rx_slots(NULL, p->code);
}

static bool tt_rx_switch(tt_rx *m) {
    int64_t row = m->linear[4];
    if (row > TT_RX_MAX_SEEN / (m->n + 1)) return false;
    m->seen = calloc((size_t)(m->n + 1), (size_t)row);
    if (!m->seen) return false;
    TT_COUNT(1);
    m->code = m->linear, m->linear = NULL;
    m->slots = tt_rx_slots(m->slots, m->code);
    return true;
}

static void tt_rx_close(tt_rx *m) {
    tt_free(m->slots);
    tt_free(m->fr);
    tt_free(m->un);
    tt_free(m->seen);
}

static int tt_rx_search(tt_rx *m, int64_t from, bool must, bool all, bool anchored) {
    int64_t start = from;
    while (start <= m->n) {
        int r = tt_rx_run(m, start, must && start == from, all);
        if (r == TT_RX_SLOW && tt_rx_switch(m)) continue;
        if (r != 0 || anchored) return r;
        start++;
    }
    return 0;
}

static uint32_t *tt_rx_decode(const char *p, int64_t bytes, int64_t *n) {
    uint32_t *out = tt_alloc((size_t)tt_size(4, bytes, 4));
    int64_t k = 0, c = 0;
    while (k < bytes) {
        int64_t w = tt_utf8_width((unsigned char)p[k]);
        if (w > bytes - k) w = bytes - k;
        out[c++] = tt_utf8_decode(p + k, w);
        k += w;
    }
    *n = c;
    return out;
}

typedef struct {
    int64_t *reached;
    int32_t *todo, *now, *next;
    int64_t count;
} tt_rx_threads;

static bool tt_rx_spread(const tt_rx *m, tt_rx_threads *t, int64_t pc, int64_t pos) {
    int64_t top = 0;
    t->todo[top++] = (int32_t)pc;
    while (top > 0) {
        int32_t at = t->todo[--top];
        if (t->reached[at] == pos) continue;
        t->reached[at] = pos;
        const int32_t *op = m->code + at;
        switch (op[0]) {
        case TT_RX_MATCH: return true;
        case TT_RX_FAIL: break;
        case TT_RX_SPLIT:
            t->todo[top++] = op[1];
            t->todo[top++] = op[2];
            break;
        case TT_RX_JMP: t->todo[top++] = op[1]; break;
        case TT_RX_AT:
            if (tt_rx_at(m, op[1], pos)) t->todo[top++] = at + 2;
            break;
        default: t->next[t->count++] = at;
        }
    }
    return false;
}

static bool tt_rx_advance(const tt_rx *m, tt_rx_threads *t, int64_t pos) {
    int32_t *now = t->next;
    int64_t count = t->count;
    t->next = t->now, t->now = now, t->count = 0;
    for (int64_t k = 0; k < count; k++) {
        const int32_t *op = m->code + now[k];
        if (tt_rx_one(op, m->in[pos - 1], m->more) && tt_rx_spread(m, t, now[k] + tt_rx_words(op), pos)) return true;
    }
    return tt_rx_spread(m, t, TT_RX_HEAD, pos);
}

static bool tt_regex_search(const int32_t *code, tt_re_unicode more, const char *s, int64_t bytes) {
    int64_t n = 0, words = code[0];
    uint32_t *in = tt_rx_decode(s, bytes, &n);
    tt_rx m = {.code = code, .more = more, .in = in, .n = n};
    tt_rx_threads t = {.reached = tt_alloc((size_t)tt_size(0, words, (int64_t)sizeof(int64_t)))};
    int32_t *room = tt_alloc((size_t)tt_size(4, words, 3 * (int64_t)sizeof(int32_t)));
    t.now = room, t.next = room + words, t.todo = room + 2 * words;
    for (int64_t k = 0; k < words; k++) t.reached[k] = -1;
    bool found = tt_rx_spread(&m, &t, TT_RX_HEAD, 0);
    for (int64_t pos = 1; pos <= n && !found; pos++) found = tt_rx_advance(&m, &t, pos);
    tt_free(room);
    tt_free(t.reached);
    tt_free(in);
    return found;
}

#endif
