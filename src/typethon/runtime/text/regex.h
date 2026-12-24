#ifndef TT_REGEX_H
#define TT_REGEX_H

typedef uint32_t (*tt_re_unicode)(int category, uint32_t c);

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
enum { TT_RX_FIRST = 5, TT_RX_READY = 9, TT_RX_HEAD = 10, TT_RX_EMPTY_BOUNDARY = 1 };
enum { TT_RX_ANYWHERE = 1, TT_RX_FILTERED };
enum { TT_RX_BITS = 3, TT_RX_ITEMS = 7 };
enum { TT_RX_FULL = -1, TT_RX_SLOW = -2 };
#define TT_RX_MAX_FRAMES ((int64_t)1 << 22)
#define TT_RX_MAX_UNDO ((int64_t)1 << 23)
#define TT_RX_MAX_SEEN ((int64_t)1 << 28)
#define TT_RX_FREE_STEPS 4096

typedef struct {
    int32_t *code, *linear;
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
    const unsigned char *narrow;
    const uint32_t *wide;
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
    if (c >= 0x80) in = !(cat & 8) && more && more(base, c) != 0;
    else if (base == 0) in = c >= '0' && c <= '9';
    else if (base == 2) in = c == ' ' || (c >= 9 && c <= 13) || (c >= 28 && c <= 31 && !(cat & 24));
    else in = (c >= '0' && c <= '9') || ((c | 32) >= 'a' && (c | 32) <= 'z') || c == '_';
    return (cat & 1) ? !in : in;
}

static bool tt_rx_in_items(const int32_t *op, uint32_t c, tt_re_unicode more) {
    bool hit = false;
    for (int32_t k = 0; k < op[2] && !hit; k++) {
        const int32_t *item = op + TT_RX_ITEMS + 3 * (int64_t)k;
        hit = item[0] == 0 ? c >= (uint32_t)item[1] && c <= (uint32_t)item[2] : tt_rx_category(item[1], c, more);
    }
    return hit != (op[1] != 0);
}

static bool tt_rx_bit(const int32_t *bits, uint32_t c) { return ((uint32_t)bits[c >> 5] >> (c & 31)) & 1; }

static bool tt_rx_one(const int32_t *item, uint32_t c, tt_re_unicode more) {
    switch (item[0]) {
    case TT_RX_CHAR: return c == (uint32_t)item[1];
    case TT_RX_ANY: return c != '\n';
    case TT_RX_ANY_ALL: return true;
    default: return c < 0x80 ? tt_rx_bit(item + TT_RX_BITS, c) : tt_rx_in_items(item, c, more);
    }
}

static int64_t tt_rx_words(const int32_t *item) {
    return item[0] == TT_RX_CHAR ? 2 : item[0] == TT_RX_SET ? TT_RX_ITEMS + 3 * (int64_t)item[2] : 1;
}

static inline uint32_t tt_rx_char(const tt_rx *m, int64_t i) { return m->narrow ? m->narrow[i] : m->wide[i]; }

static bool tt_rx_is_word(const tt_rx *m, int64_t i, bool ascii) {
    return tt_rx_category(4 | (ascii ? 8 : 0), tt_rx_char(m, i), m->more);
}

static bool tt_rx_at(const tt_rx *m, int kind, int64_t pos) {
    int64_t n = m->n;
    switch (kind) {
    case TT_RX_BEGIN: return pos == 0;
    case TT_RX_END_EXACT: return pos == n;
    case TT_RX_END_NEWLINE: return pos == n || (pos + 1 == n && tt_rx_char(m, pos) == '\n');
    case TT_RX_BEGIN_LINE: return pos == 0 || tt_rx_char(m, pos - 1) == '\n';
    case TT_RX_END_LINE: return pos == n || tt_rx_char(m, pos) == '\n';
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
            if (f->pos >= m->n || !tt_rx_one(op + 4, tt_rx_char(m, f->pos), m->more)) {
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

static uint32_t tt_rx_lower(const tt_rx *m, uint32_t c, int32_t folds) {
    if (!folds) return c;
    if (c < 0x80) return c - 'A' < 26u ? c + 32 : c;
    return folds == 2 && m->more ? m->more(6, c) : c;
}

static bool tt_rx_backref(const tt_rx *m, const int32_t *op, int64_t *pos) {
    int64_t s;
    if (!tt_rx_group_text(m, op[1], &s)) return false;
    int64_t len = m->slots[2 * (int64_t)op[1] + 1] - s;
    if (*pos + len > m->n) return false;
    for (int64_t k = 0; k < len; k++) {
        uint32_t a = tt_rx_char(m, s + k), b = tt_rx_char(m, *pos + k);
        if (a != b && tt_rx_lower(m, a, op[2]) != tt_rx_lower(m, b, op[2])) return false;
    }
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

static int64_t tt_rx_count(const tt_rx *m, const int32_t *item, int64_t pos, int64_t most) {
    int64_t count = 0;
    if (m->narrow && item[0] == TT_RX_SET) {
        while (count < most && tt_rx_bit(item + TT_RX_BITS, m->narrow[pos + count])) count++;
    } else {
        while (count < most && tt_rx_one(item, tt_rx_char(m, pos + count), m->more)) count++;
    }
    return count;
}

static bool tt_rx_repeat_one(tt_rx *m, const int32_t *op, int64_t *pc, int64_t *pos) {
    int64_t low = op[1], high = op[2], len = op[3], room = m->n - *pos, count;
    const int32_t *item = op + 4;
    if (op[0] == TT_RX_REP1_MIN) {
        if (low > room) return false;
        count = tt_rx_count(m, item, *pos, low);
        if (count < low) return false;
        if (high < 0 || high > low) tt_rx_push(m, TT_RX_LAZY, *pc, *pos + low, high < 0 ? -1 : high - low);
    } else {
        int64_t most = high < 0 || high > room ? room : high;
        count = tt_rx_count(m, item, *pos, most);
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
        if (!single || !tt_rx_one(op, tt_rx_char(m, *pos), m->more)) return false;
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
    case TT_RX_BACKREF: *pc += 3; return tt_rx_backref(m, op, pos);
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

typedef struct {
    int32_t *code;
    bool *held;
    int32_t *todo;
    int64_t top;
    bool open;
} tt_rx_starts;

static void tt_rx_start_at(tt_rx_starts *t, int64_t pc) {
    if (t->held[pc]) return;
    t->held[pc] = true;
    t->todo[t->top++] = (int32_t)pc;
}

static void tt_rx_start_with(tt_rx_starts *t, const int32_t *op) {
    for (uint32_t c = 0; c < 0x80; c++) {
        if (tt_rx_one(op, c, NULL)) t->code[TT_RX_FIRST + (c >> 5)] |= (int32_t)(1u << (c & 31));
    }
}

static void tt_rx_start_from(tt_rx_starts *t, int64_t pc) {
    const int32_t *op = t->code + pc;
    switch (op[0]) {
    case TT_RX_CHAR:
    case TT_RX_ANY:
    case TT_RX_ANY_ALL:
    case TT_RX_SET: tt_rx_start_with(t, op); break;
    case TT_RX_REP1_MAX:
    case TT_RX_REP1_MIN:
        tt_rx_start_with(t, op + 4);
        if (op[1] == 0) tt_rx_start_at(t, pc + 4 + op[3]);
        break;
    case TT_RX_SPLIT:
        tt_rx_start_at(t, op[1]);
        tt_rx_start_at(t, op[2]);
        break;
    case TT_RX_JMP: tt_rx_start_at(t, op[1]); break;
    case TT_RX_AT:
    case TT_RX_MARK: tt_rx_start_at(t, pc + 2); break;
    case TT_RX_REPEAT: tt_rx_start_at(t, op[4]); break;
    case TT_RX_MAX_UNTIL:
    case TT_RX_MIN_UNTIL:
        tt_rx_start_at(t, op[4]);
        tt_rx_start_at(t, pc + 5);
        break;
    case TT_RX_COND:
        tt_rx_start_at(t, pc + 3);
        tt_rx_start_at(t, op[2]);
        break;
    case TT_RX_ASSERT: tt_rx_start_at(t, op[3]); break;
    case TT_RX_ATOMIC:
    case TT_RX_END: tt_rx_start_at(t, pc + 1); break;
    case TT_RX_SEEN: tt_rx_start_at(t, pc + 3 + 3 * (int64_t)op[2]); break;
    case TT_RX_FAIL: break;
    default: t->open = true; break;
    }
}

static int64_t tt_rx_size(const int32_t *op) {
    static const int8_t sizes[] = {
        [TT_RX_MATCH] = 1, [TT_RX_SPLIT] = 3, [TT_RX_JMP] = 2, [TT_RX_AT] = 2, [TT_RX_MARK] = 2, [TT_RX_REPEAT] = 5,
        [TT_RX_MAX_UNTIL] = 5, [TT_RX_MIN_UNTIL] = 5, [TT_RX_REP1_MAX] = 4, [TT_RX_REP1_MIN] = 4, [TT_RX_BACKREF] = 3,
        [TT_RX_COND] = 3, [TT_RX_ASSERT] = 4, [TT_RX_ATOMIC] = 1, [TT_RX_END] = 1, [TT_RX_FAIL] = 1
    };
    if (op[0] >= TT_RX_CHAR && op[0] <= TT_RX_SET) return tt_rx_words(op);
    return op[0] == TT_RX_SEEN ? 3 + 3 * (int64_t)op[2] : sizes[op[0]];
}

static void tt_rx_fill_sets(int32_t *code) {
    for (int64_t pc = TT_RX_HEAD; pc < code[0]; pc += tt_rx_size(code + pc)) {
        int32_t *op = code + pc;
        if (op[0] != TT_RX_SET) continue;
        for (uint32_t c = 0; c < 0x80; c++) {
            if (tt_rx_in_items(op, c, NULL)) op[TT_RX_BITS + (c >> 5)] |= (int32_t)(1u << (c & 31));
        }
    }
}

static void tt_rx_prepare(int32_t *code) {
    if (!code || code[TT_RX_READY]) return;
    int64_t words = code[0];
    tt_rx_fill_sets(code);
    tt_rx_starts t = {.code = code, .held = tt_alloc((size_t)words)};
    t.todo = tt_alloc((size_t)tt_size(0, words, (int64_t)sizeof(int32_t)));
    memset(t.held, 0, (size_t)words);
    tt_rx_start_at(&t, TT_RX_HEAD);
    while (t.top > 0 && !t.open) tt_rx_start_from(&t, t.todo[--t.top]);
    tt_free(t.held);
    tt_free(t.todo);
    code[TT_RX_READY] = t.open ? TT_RX_ANYWHERE : TT_RX_FILTERED;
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

static void tt_rx_read(tt_rx *m, const char *p, int64_t bytes, int64_t chars) {
    m->n = chars;
    if (bytes == chars) m->narrow = (const unsigned char *)p;
    else m->wide = tt_rx_decode(p, bytes, &m->n);
}

static void tt_rx_read_bytes(tt_rx *m, const unsigned char *p, int64_t n) {
    unsigned char high = 0;
    for (int64_t i = 0; i < n; i++) high |= p[i];
    m->n = n;
    if (high < 128) {
        m->narrow = p;
        return;
    }
    uint32_t *wide = tt_alloc((size_t)tt_size(0, n, 4));
    for (int64_t i = 0; i < n; i++) wide[i] = p[i];
    m->wide = wide;
}

static void tt_rx_open(tt_rx *m, const tt_rx_prog *p, int64_t n) {
    tt_rx_prepare(p->code);
    tt_rx_prepare(p->linear);
    m->code = p->code, m->linear = p->linear, m->more = p->more, m->n = n, m->nslots = p->code[1];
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
    tt_free((void *)(uintptr_t)m->wide);
}

static int64_t tt_rx_next_start(const tt_rx *m, int64_t at) {
    const int32_t *first = m->code + TT_RX_FIRST;
    if (m->narrow) {
        while (at < m->n && !tt_rx_bit(first, m->narrow[at])) at++;
        return at;
    }
    while (at < m->n && m->wide[at] < 0x80 && !tt_rx_bit(first, m->wide[at])) at++;
    return at;
}

static int tt_rx_search(tt_rx *m, int64_t from, bool must, bool all, bool anchored) {
    int64_t start = from;
    bool filtered = m->code[TT_RX_READY] == TT_RX_FILTERED;
    while (start <= m->n) {
        if (filtered && !anchored) start = tt_rx_next_start(m, start);
        if (filtered && start >= m->n) return 0;
        int r = tt_rx_run(m, start, must && start == from, all);
        if (r == TT_RX_SLOW && tt_rx_switch(m)) continue;
        if (r != 0 || anchored) return r;
        start++;
    }
    return 0;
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
        if (tt_rx_one(op, tt_rx_char(m, pos - 1), m->more) && tt_rx_spread(m, t, now[k] + tt_rx_words(op), pos)) return true;
    }
    return tt_rx_spread(m, t, TT_RX_HEAD, pos);
}

static bool tt_regex_search(int32_t *code, tt_re_unicode more, const char *s, int64_t bytes) {
    int64_t words = code[0];
    tt_rx m = {.code = code, .more = more};
    tt_rx_prepare(code);
    tt_rx_read(&m, s, bytes, tt_count_chars(s, bytes));
    tt_rx_threads t = {.reached = tt_alloc((size_t)tt_size(0, words, (int64_t)sizeof(int64_t)))};
    int32_t *room = tt_alloc((size_t)tt_size(4, words, 3 * (int64_t)sizeof(int32_t)));
    t.now = room, t.next = room + words, t.todo = room + 2 * words;
    for (int64_t k = 0; k < words; k++) t.reached[k] = -1;
    bool found = tt_rx_spread(&m, &t, TT_RX_HEAD, 0);
    for (int64_t pos = 1; pos <= m.n && !found; pos++) found = tt_rx_advance(&m, &t, pos);
    tt_free(room);
    tt_free(t.reached);
    tt_free((void *)(uintptr_t)m.wide);
    return found;
}

#endif
