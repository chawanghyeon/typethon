#ifndef TT_REGEX_PARSE_H
#define TT_REGEX_PARSE_H

enum {
    TT_RP_LITERAL = 1, TT_RP_NOT_LITERAL, TT_RP_RANGE, TT_RP_CATEGORY, TT_RP_ANY, TT_RP_IN, TT_RP_AT, TT_RP_GROUPREF,
    TT_RP_FAILURE, TT_RP_ARM, TT_RP_BRANCH, TT_RP_REPEAT, TT_RP_GROUP, TT_RP_ATOMIC, TT_RP_LOOK, TT_RP_COND
};
enum {
    TT_RP_I = 2, TT_RP_L = 4, TT_RP_M = 8, TT_RP_S = 16, TT_RP_U = 32, TT_RP_X = 64, TT_RP_A = 256,
    TT_RP_TYPES = TT_RP_A | TT_RP_L | TT_RP_U,
    TT_RP_KNOWN = TT_RP_TYPES | TT_RP_I | TT_RP_M | TT_RP_S | TT_RP_X
};
enum { TT_RP_START, TT_RP_START_TEXT, TT_RP_STOP, TT_RP_STOP_TEXT, TT_RP_EDGE, TT_RP_NO_EDGE };
enum { TT_RP_GREEDY, TT_RP_LAZY, TT_RP_POSSESSIVE };
enum { TT_RP_DEPTH = 250, TT_RP_LONGEST = 100000 };
#define TT_RP_MAXREPEAT INT64_C(4294967295)
#define TT_RP_HUGE ((int64_t)1 << 40)
#define TT_RP_WIDE ((int64_t)1 << 61)
#define TT_RP_EACH(k, p, s) for (int32_t k = (s).first; k; k = (p)->nodes[k].next)

typedef struct {
    int32_t first, last, count;
} tt_rp_seq;

typedef struct {
    int32_t op, next, kind;
    int64_t low, high, add, removed;
    tt_rp_seq body, other;
} tt_rp_node;

typedef struct {
    int32_t op, node;
    int64_t low, high;
} tt_rp_item;

typedef struct {
    int64_t at;
    int width;
} tt_rp_token;

typedef struct {
    int64_t from, to;
} tt_rp_name;

typedef struct {
    int64_t low, high;
} tt_rp_width;

typedef struct {
    tt_rp_name name;
    uint64_t hash;
    tt_rp_width width;
    bool closed;
} tt_rp_group;

typedef struct {
    int64_t group, at;
} tt_rp_use;

typedef struct {
    const char *text;
    uint32_t *in;
    int64_t n, index, flags, behind, where;
    int width;
    bool failed, raises;
    tt_error error;
    tt_text why;
    tt_rp_node *nodes;
    tt_rp_group *groups;
    tt_rp_use *uses;
    int64_t nnodes, capnodes, ngroups, capgroups, nuses, capuses;
} tt_rp;

static int64_t tt_rp_tell(const tt_rp *p) { return p->index - p->width; }

static bool tt_rp_stop(tt_rp *p, int64_t where, const char *message) {
    if (p->failed) return false;
    p->failed = true, p->where = where, p->width = 0;
    tt_text_put(&p->why, message, strlen(message));
    return true;
}

static void tt_rp_raise(tt_rp *p, tt_error error, const char *message) {
    if (tt_rp_stop(p, -1, message)) p->raises = true, p->error = error;
}

static void tt_rp_put(tt_rp *p, tt_str part) { tt_text_put(&p->why, part.ptr, (size_t)part.len); }

static int64_t tt_rp_bytes(const tt_rp *p, int64_t from, int64_t chars) {
    int64_t at = from;
    for (int64_t k = 0; k < chars; k++) at += tt_utf8_width((unsigned char)p->text[at]);
    return at;
}

static tt_str tt_rp_slice(const tt_rp *p, int64_t from, int64_t to) {
    int64_t start = tt_rp_bytes(p, 0, from), end = tt_rp_bytes(p, start, to - from);
    return tt_str_view(p->text + start, end - start);
}

static bool tt_rp_quote(tt_rp *p, int64_t where, const char *message, int64_t from, int64_t to) {
    if (!tt_rp_stop(p, where, message)) return false;
    tt_rp_put(p, tt_rp_slice(p, from, to));
    return true;
}

static bool tt_rp_misnamed(tt_rp *p, const char *message, tt_rp_name name) {
    if (!tt_rp_stop(p, name.from, message)) return false;
    tt_str part = tt_rp_slice(p, name.from, name.to);
    tt_text *was = tt_capture(&p->why);
    tt_repr_str(&part);
    tt_capture(was);
    return true;
}

static void tt_rp_missing_group(tt_rp *p, int64_t where, int64_t group) {
    char digits[24];
    if (tt_rp_stop(p, where, "invalid group reference ")) tt_rp_put(p, tt_int_text(digits, group));
}

static void tt_rp_advance(tt_rp *p) {
    int64_t at = p->index;
    p->width = 0;
    if (p->failed || at >= p->n) return;
    if (p->in[at] == '\\' && at + 1 == p->n) {
        tt_rp_stop(p, at, "bad escape (end of pattern)");
        return;
    }
    p->width = p->in[at] == '\\' ? 2 : 1;
    p->index = at + p->width;
}

static uint32_t tt_rp_char(const tt_rp *p, tt_rp_token t) { return t.width == 1 ? p->in[t.at] : 0; }

static bool tt_rp_is(const tt_rp *p, tt_rp_token t, uint32_t c) { return t.width == 1 && p->in[t.at] == c; }

static tt_rp_token tt_rp_next(const tt_rp *p) { return (tt_rp_token){tt_rp_tell(p), p->width}; }

static tt_rp_token tt_rp_get(tt_rp *p) {
    tt_rp_token t = tt_rp_next(p);
    tt_rp_advance(p);
    return t;
}

static tt_rp_token tt_rp_need(tt_rp *p) {
    tt_rp_token t = tt_rp_get(p);
    if (!t.width) tt_rp_stop(p, t.at, "unexpected end of pattern");
    return t;
}

static bool tt_rp_match(tt_rp *p, uint32_t c) {
    if (!tt_rp_is(p, tt_rp_next(p), c)) return false;
    tt_rp_advance(p);
    return true;
}

static bool tt_rp_digit(const tt_rp *p, int base, int64_t *value) {
    uint32_t c = p->width == 1 ? p->in[p->index - 1] : 0;
    if (c >= 0x80 || !tt_isxdigit((int)c)) return false;
    int digit = tt_isdigit((int)c) ? (int)c - '0' : tt_tolower((int)c) - 'a' + 10;
    if (digit >= base) return false;
    *value = *value * base + digit;
    if (*value > TT_RP_HUGE) *value = TT_RP_HUGE;
    return true;
}

static int64_t tt_rp_number(tt_rp *p, int64_t most, int base, int64_t first) {
    int64_t value = first;
    while (most-- > 0 && tt_rp_digit(p, base, &value)) tt_rp_advance(p);
    return value;
}

static int32_t tt_rp_make(tt_rp *p, tt_rp_node node) {
    p->nodes = tt_rx_grow(p->nodes, &p->capnodes, p->nnodes + 1, (int64_t)sizeof(tt_rp_node));
    p->nodes[p->nnodes] = node;
    return (int32_t)p->nnodes++;
}

static void tt_rp_splice(tt_rp *p, tt_rp_seq *s, tt_rp_seq more) {
    if (!more.count) return;
    if (s->count) p->nodes[s->last].next = more.first;
    else s->first = more.first;
    s->last = more.last, s->count += more.count;
}

static void tt_rp_link(tt_rp *p, tt_rp_seq *s, int32_t node) {
    p->nodes[node].next = 0;
    tt_rp_splice(p, s, (tt_rp_seq){node, node, 1});
}

static void tt_rp_add(tt_rp *p, tt_rp_seq *s, tt_rp_node node) {
    int32_t made = tt_rp_make(p, node);
    tt_rp_link(p, s, made);
}

static tt_rp_node tt_rp_one(int64_t c) { return (tt_rp_node){.op = TT_RP_LITERAL, .low = c, .high = c}; }

static bool tt_rp_same_item(const tt_rp_item *a, const tt_rp_item *b) {
    return a->op == b->op && a->low == b->low && a->high == b->high;
}

static int tt_rp_by_node(const void *a, const void *b) {
    const tt_rp_item *x = a, *y = b;
    return (x->node > y->node) - (x->node < y->node);
}

static int tt_rp_by_value(const void *a, const void *b) {
    const tt_rp_item *x = a, *y = b;
    if (x->op != y->op) return x->op < y->op ? -1 : 1;
    if (x->low != y->low) return x->low < y->low ? -1 : 1;
    if (x->high != y->high) return x->high < y->high ? -1 : 1;
    return tt_rp_by_node(a, b);
}

static tt_rp_seq tt_rp_unique(tt_rp *p, tt_rp_seq s) {
    if (s.count < 2) return s;
    tt_rp_item *items = tt_alloc((size_t)tt_size(0, s.count, (int64_t)sizeof(tt_rp_item)));
    size_t n = 0, kept = 0;
    TT_RP_EACH(k, p, s) items[n++] = (tt_rp_item){p->nodes[k].op, k, p->nodes[k].low, p->nodes[k].high};
    qsort(items, n, sizeof *items, tt_rp_by_value);
    for (size_t k = 0; k < n; k++)
        if (kept == 0 || !tt_rp_same_item(&items[kept - 1], &items[k])) items[kept++] = items[k];
    qsort(items, kept, sizeof *items, tt_rp_by_node);
    tt_rp_seq out = {0};
    for (size_t k = 0; k < kept; k++) tt_rp_link(p, &out, items[k].node);
    tt_free(items);
    return out;
}

static int64_t tt_rp_times(int64_t a, int64_t b) {
    int64_t product;
    return __builtin_mul_overflow(a, b, &product) || product > TT_RP_WIDE ? TT_RP_WIDE : product;
}

static tt_rp_width tt_rp_measure(const tt_rp *p, tt_rp_seq s);

static tt_rp_width tt_rp_between(tt_rp_width a, tt_rp_width b) {
    return (tt_rp_width){a.low < b.low ? a.low : b.low, a.high > b.high ? a.high : b.high};
}

static tt_rp_width tt_rp_extent(const tt_rp *p, const tt_rp_node *node) {
    tt_rp_width w = {0, 0};
    switch (node->op) {
    case TT_RP_LITERAL:
    case TT_RP_NOT_LITERAL:
    case TT_RP_ANY:
    case TT_RP_IN: return (tt_rp_width){1, 1};
    case TT_RP_GROUPREF: return p->groups[node->low].width;
    case TT_RP_ARM:
    case TT_RP_GROUP:
    case TT_RP_ATOMIC: return tt_rp_measure(p, node->body);
    case TT_RP_COND: return tt_rp_between(tt_rp_measure(p, node->body), tt_rp_measure(p, node->other));
    case TT_RP_BRANCH:
        w.low = TT_RP_WIDE;
        TT_RP_EACH(k, p, node->body) w = tt_rp_between(w, tt_rp_extent(p, &p->nodes[k]));
        return w;
    case TT_RP_REPEAT:
        w = tt_rp_measure(p, node->body);
        w.low = tt_rp_times(w.low, node->low);
        w.high = node->high >= 0 ? tt_rp_times(w.high, node->high) : w.high ? TT_RP_WIDE : 0;
        return w;
    default: return w;
    }
}

static tt_rp_width tt_rp_measure(const tt_rp *p, tt_rp_seq s) {
    tt_rp_width total = {0, 0};
    TT_RP_EACH(k, p, s) {
        tt_rp_width w = tt_rp_extent(p, &p->nodes[k]);
        total.low = total.low + w.low > TT_RP_WIDE ? TT_RP_WIDE : total.low + w.low;
        total.high = total.high + w.high > TT_RP_WIDE ? TT_RP_WIDE : total.high + w.high;
    }
    return total;
}

static tt_rp_name tt_rp_until(tt_rp *p, uint32_t stop) {
    tt_rp_name name = {tt_rp_tell(p), 0};
    while (p->width && !tt_rp_is(p, tt_rp_next(p), stop)) tt_rp_advance(p);
    name.to = tt_rp_tell(p);
    bool closed = tt_rp_match(p, stop);
    if (name.to == name.from) tt_rp_stop(p, name.from, "missing group name");
    else if (!closed && stop == '>') tt_rp_stop(p, name.from, "missing >, unterminated name");
    else if (!closed) tt_rp_stop(p, name.from, "missing ), unterminated name");
    return name;
}

static bool tt_rp_valid(tt_rp *p, tt_rp_name name) {
    bool good = name.to > name.from && tt_char_xid_start(p->in[name.from]);
    for (int64_t k = name.from + 1; good && k < name.to; k++) good = tt_char_xid_continue(p->in[k]);
    if (!good) tt_rp_misnamed(p, "bad character in group name ", name);
    return !p->failed;
}

static uint64_t tt_rp_hash(const tt_rp *p, tt_rp_name name) {
    uint64_t h = UINT64_C(14695981039346656037);
    for (int64_t k = name.from; k < name.to; k++) h = (h ^ p->in[k]) * UINT64_C(1099511628211);
    return h;
}

static int64_t tt_rp_find(const tt_rp *p, tt_rp_name name) {
    uint64_t hash = tt_rp_hash(p, name);
    int64_t size = name.to - name.from;
    for (int64_t g = 1; size > 0 && g < p->ngroups; g++) {
        const tt_rp_group *held = &p->groups[g];
        if (held->hash != hash || held->name.to - held->name.from != size) continue;
        if (memcmp(p->in + held->name.from, p->in + name.from, (size_t)size * sizeof(uint32_t)) == 0) return g;
    }
    return 0;
}

static int64_t tt_rp_known(tt_rp *p, tt_rp_name name) {
    int64_t g = tt_rp_valid(p, name) ? tt_rp_find(p, name) : 0;
    if (!g) tt_rp_misnamed(p, "unknown group name ", name);
    return g;
}

static int64_t tt_rp_open(tt_rp *p, tt_rp_name name) {
    int64_t g = p->ngroups, held = tt_rp_find(p, name);
    if (held && tt_rp_misnamed(p, "redefinition of group name ", name)) {
        tt_text *was = tt_capture(&p->why);
        tt_out_format(" as group %lld; was group %lld", (long long)g, (long long)held);
        tt_capture(was);
    }
    p->groups = tt_rx_grow(p->groups, &p->capgroups, g + 1, (int64_t)sizeof(tt_rp_group));
    p->groups[g] = (tt_rp_group){.name = name, .hash = tt_rp_hash(p, name)};
    p->ngroups++;
    return g;
}

static void tt_rp_check_behind(tt_rp *p, int64_t group) {
    if (p->behind < 0) return;
    if (group >= p->ngroups || !p->groups[group].closed)
        tt_rp_stop(p, tt_rp_tell(p), "cannot refer to an open group");
    else if (group >= p->behind)
        tt_rp_stop(p, tt_rp_tell(p), "cannot refer to group defined in the same lookbehind subpattern");
}

static int64_t tt_rp_control(uint32_t c) {
    switch (c) {
    case 'a': return '\a';
    case 'b': return '\b';
    case 'f': return '\f';
    case 'n': return '\n';
    case 'r': return '\r';
    case 't': return '\t';
    case 'v': return '\v';
    case '\\': return '\\';
    default: return -1;
    }
}

static int64_t tt_rp_category(uint32_t c) {
    switch (c) {
    case 'd': return 0;
    case 'D': return 1;
    case 's': return 2;
    case 'S': return 3;
    case 'w': return 4;
    case 'W': return 5;
    default: return -1;
    }
}

static int64_t tt_rp_anchor(uint32_t c) {
    switch (c) {
    case 'A': return TT_RP_START_TEXT;
    case 'Z': return TT_RP_STOP_TEXT;
    case 'z': return TT_PYTHON >= 314 ? TT_RP_STOP_TEXT : -1;
    case 'b': return TT_RP_EDGE;
    case 'B': return TT_RP_NO_EDGE;
    default: return -1;
    }
}

static bool tt_rp_code_point(tt_rp *p, tt_rp_token t, int64_t *code) {
    uint32_t c = p->in[t.at + 1];
    int64_t most = c == 'x' ? 2 : c == 'u' ? 4 : c == 'U' ? 8 : 0;
    if (c == 'N') tt_rp_stop(p, t.at, "a named character \\N{...} is not supported in a pattern read at run time");
    if (!most) return c == 'N';
    *code = tt_rp_number(p, most, 16, 0);
    int64_t end = tt_rp_tell(p);
    if (end - t.at != most + 2) tt_rp_quote(p, t.at, "incomplete escape ", t.at, end);
    else if (*code > 0x10FFFF) tt_rp_quote(p, t.at, "bad escape ", t.at, end);
    return true;
}

static int64_t tt_rp_octal(tt_rp *p, tt_rp_token t, int64_t code) {
    if (code > 0377 && tt_rp_quote(p, t.at, "octal escape value ", t.at, tt_rp_tell(p)))
        tt_text_put(&p->why, " outside of range 0-0o377", 25);
    return code;
}

static int64_t tt_rp_other_escape(tt_rp *p, tt_rp_token t) {
    uint32_t c = p->in[t.at + 1];
    int64_t code = tt_rp_control(c);
    if (code >= 0 || tt_rp_code_point(p, t, &code)) return code;
    if (c < 0x80 && tt_isalnum((int)c)) tt_rp_quote(p, t.at, "bad escape ", t.at, t.at + 2);
    return c;
}

static void tt_rp_reference(tt_rp *p, tt_rp_seq *out, tt_rp_token t) {
    int64_t first = (int64_t)p->in[t.at + 1] - '0', group = first;
    if (tt_rp_digit(p, 10, &group)) {
        int64_t second = group % 10, octal = 8 * first + second;
        tt_rp_advance(p);
        if (first < 8 && second < 8 && tt_rp_digit(p, 8, &octal)) {
            tt_rp_advance(p);
            tt_rp_add(p, out, tt_rp_one(tt_rp_octal(p, t, octal)));
            return;
        }
    }
    if (group >= p->ngroups) tt_rp_missing_group(p, t.at + 1, group);
    else if (!p->groups[group].closed) tt_rp_stop(p, t.at, "cannot refer to an open group");
    else tt_rp_check_behind(p, group);
    tt_rp_add(p, out, (tt_rp_node){.op = TT_RP_GROUPREF, .low = group});
}

static void tt_rp_escape(tt_rp *p, tt_rp_seq *out, tt_rp_token t) {
    uint32_t c = p->in[t.at + 1];
    int64_t anchor = tt_rp_anchor(c), category = tt_rp_category(c);
    if (anchor >= 0) {
        tt_rp_add(p, out, (tt_rp_node){.op = TT_RP_AT, .low = anchor});
    } else if (category >= 0) {
        tt_rp_seq held = {0};
        tt_rp_add(p, &held, (tt_rp_node){.op = TT_RP_CATEGORY, .low = category});
        tt_rp_add(p, out, (tt_rp_node){.op = TT_RP_IN, .body = held});
    } else if (c >= '1' && c <= '9') {
        tt_rp_reference(p, out, t);
    } else {
        int64_t code = c == '0' ? tt_rp_number(p, 2, 8, 0) : tt_rp_other_escape(p, t);
        tt_rp_add(p, out, tt_rp_one(code));
    }
}

static tt_rp_node tt_rp_member(tt_rp *p, tt_rp_token t) {
    uint32_t c = p->in[t.at + t.width - 1];
    if (t.width == 1) return tt_rp_one(c);
    int64_t category = tt_rp_category(c);
    if (category >= 0) return (tt_rp_node){.op = TT_RP_CATEGORY, .low = category};
    if (c >= '0' && c <= '7') return tt_rp_one(tt_rp_octal(p, t, tt_rp_number(p, 2, 8, (int64_t)c - '0')));
    return tt_rp_one(tt_rp_other_escape(p, t));
}

static void tt_rp_bad_range(tt_rp *p, tt_rp_token low, tt_rp_token high) {
    int64_t where = tt_rp_tell(p) - low.width - 1 - high.width;
    if (!tt_rp_quote(p, where, "bad character range ", low.at, low.at + low.width)) return;
    tt_text_put(&p->why, "-", 1);
    tt_rp_put(p, tt_rp_slice(p, high.at, high.at + high.width));
}

static bool tt_rp_class_item(tt_rp *p, tt_rp_seq *set, tt_rp_token this, int64_t here) {
    tt_rp_node low = tt_rp_member(p, this);
    if (!tt_rp_match(p, '-')) {
        tt_rp_add(p, set, low);
        return true;
    }
    tt_rp_token that = tt_rp_get(p);
    if (!that.width) return tt_rp_stop(p, here, "unterminated character set");
    if (tt_rp_is(p, that, ']')) {
        tt_rp_add(p, set, low);
        tt_rp_add(p, set, tt_rp_one('-'));
        return false;
    }
    tt_rp_node high = tt_rp_member(p, that);
    if (low.op != TT_RP_LITERAL || high.op != TT_RP_LITERAL || high.low < low.low) tt_rp_bad_range(p, this, that);
    tt_rp_add(p, set, (tt_rp_node){.op = TT_RP_RANGE, .low = low.low, .high = high.low});
    return true;
}

static void tt_rp_class(tt_rp *p, tt_rp_seq *out) {
    int64_t here = tt_rp_tell(p) - 1;
    bool negated = tt_rp_match(p, '^');
    tt_rp_seq set = {0};
    for (;;) {
        tt_rp_token this = tt_rp_get(p);
        if (!this.width) tt_rp_stop(p, here, "unterminated character set");
        if (p->failed) return;
        if (tt_rp_is(p, this, ']') && set.count) break;
        if (!tt_rp_class_item(p, &set, this, here)) break;
    }
    set = tt_rp_unique(p, set);
    tt_rp_node made = {.op = TT_RP_IN, .kind = negated, .body = set};
    if (set.count == 1 && p->nodes[set.first].op == TT_RP_LITERAL) {
        made = tt_rp_one(p->nodes[set.first].low);
        if (negated) made.op = TT_RP_NOT_LITERAL;
    }
    tt_rp_add(p, out, made);
}

static bool tt_rp_bounds(tt_rp *p, tt_rp_node *made) {
    int64_t here = tt_rp_tell(p);
    if (tt_rp_is(p, tt_rp_next(p), '}')) return false;
    int64_t low = tt_rp_number(p, INT64_MAX, 10, 0), high = low;
    bool bounded = tt_rp_tell(p) > here;
    if (tt_rp_match(p, ',')) {
        int64_t from = tt_rp_tell(p);
        high = tt_rp_number(p, INT64_MAX, 10, 0);
        bounded = tt_rp_tell(p) > from;
    }
    if (!tt_rp_match(p, '}')) {
        p->index = here;
        tt_rp_advance(p);
        return false;
    }
    made->low = low, made->high = bounded ? high : -1;
    if (low >= TT_RP_MAXREPEAT || made->high >= TT_RP_MAXREPEAT)
        tt_rp_raise(p, TT_OVERFLOW_ERROR, "the repetition number is too large");
    else if (bounded && high < low)
        tt_rp_stop(p, here, "min repeat greater than max repeat");
    return true;
}

static void tt_rp_repeat(tt_rp *p, tt_rp_seq *out, uint32_t c) {
    int64_t here = tt_rp_tell(p);
    tt_rp_node made = {.op = TT_RP_REPEAT, .low = c == '+', .high = c == '?' ? 1 : -1};
    if (c == '{' && !tt_rp_bounds(p, &made)) {
        tt_rp_add(p, out, tt_rp_one('{'));
        return;
    }
    tt_rp_node item = p->nodes[out->last];
    if (!out->count || item.op == TT_RP_AT) tt_rp_stop(p, here - 1, "nothing to repeat");
    if (item.op == TT_RP_REPEAT) tt_rp_stop(p, here - 1, "multiple repeat");
    if (p->failed) return;
    if (item.op == TT_RP_GROUP && !item.low && !item.add && !item.removed) made.body = item.body;
    else tt_rp_add(p, &made.body, item);
    made.kind = tt_rp_match(p, '?') ? TT_RP_LAZY : tt_rp_match(p, '+') ? TT_RP_POSSESSIVE : TT_RP_GREEDY;
    p->nodes[out->last] = made;
}

static int64_t tt_rp_flag(const tt_rp *p, tt_rp_token t) {
    switch (tt_rp_char(p, t)) {
    case 'i': return TT_RP_I;
    case 'L': return TT_RP_L;
    case 'm': return TT_RP_M;
    case 's': return TT_RP_S;
    case 'x': return TT_RP_X;
    case 'a': return TT_RP_A;
    case 'u': return TT_RP_U;
    default: return 0;
    }
}

static void tt_rp_not_a_flag(tt_rp *p, tt_rp_token t, const char *missing) {
    if (TT_PYTHON < 313 && tt_rp_is(p, t, 't')) tt_rp_stop(p, t.at, "the inline flag 't' is not supported");
    bool letter = t.width == 1 && tt_char_isalpha(p->in[t.at]);
    tt_rp_stop(p, t.at, letter ? "unknown flag" : missing);
}

static bool tt_rp_flags_added(tt_rp *p, tt_rp_token *t, tt_rp_node *made) {
    while (!tt_rp_is(p, *t, '-')) {
        int64_t flag = tt_rp_flag(p, *t), here = tt_rp_tell(p);
        if (!flag) {
            tt_rp_not_a_flag(p, *t, "missing -, : or )");
            return false;
        }
        made->add |= flag;
        if (flag == TT_RP_L) tt_rp_stop(p, here, "bad inline flags: cannot use 'L' flag with a str pattern");
        if ((flag & TT_RP_TYPES) && (made->add & TT_RP_TYPES) != flag)
            tt_rp_stop(p, here, "bad inline flags: flags 'a', 'u' and 'L' are incompatible");
        *t = tt_rp_get(p);
        if (tt_rp_is(p, *t, ')') || tt_rp_is(p, *t, ':')) return false;
    }
    return true;
}

static bool tt_rp_global_flags(tt_rp *p, tt_rp_token t, tt_rp_node *made) {
    if (!tt_rp_flags_added(p, &t, made)) {
        if (tt_rp_is(p, t, ')') && !p->failed) p->flags |= made->add;
        return tt_rp_is(p, t, ')');
    }
    t = tt_rp_get(p);
    do {
        int64_t flag = tt_rp_flag(p, t);
        if (!flag) {
            tt_rp_not_a_flag(p, t, made->removed ? "missing :" : "missing flag");
            return false;
        }
        if (flag & TT_RP_TYPES)
            tt_rp_stop(p, tt_rp_tell(p), "bad inline flags: cannot turn off flags 'a', 'u' and 'L'");
        made->removed |= flag;
        t = tt_rp_get(p);
    } while (!tt_rp_is(p, t, ':'));
    if (made->add & made->removed)
        tt_rp_stop(p, tt_rp_tell(p) - 1, "bad inline flags: flag turned on and off");
    return false;
}

static tt_rp_seq tt_rp_branches(tt_rp *p, bool verbose, int depth);
static tt_rp_seq tt_rp_items(tt_rp *p, bool verbose, int depth, bool first);

static void tt_rp_close(tt_rp *p, int64_t start) {
    if (!tt_rp_match(p, ')')) tt_rp_stop(p, start, "missing ), unterminated subpattern");
}

static void tt_rp_comment(tt_rp *p, int64_t start) {
    while (p->width && !tt_rp_is(p, tt_rp_next(p), ')')) tt_rp_advance(p);
    if (!tt_rp_match(p, ')')) tt_rp_stop(p, start, "missing ), unterminated comment");
}

static bool tt_rp_python_form(tt_rp *p, tt_rp_seq *out, tt_rp_name *name) {
    if (tt_rp_match(p, '<')) {
        *name = tt_rp_until(p, '>');
        return tt_rp_valid(p, *name);
    }
    if (tt_rp_match(p, '=')) {
        tt_rp_name used = tt_rp_until(p, ')');
        int64_t g = tt_rp_known(p, used);
        if (!p->groups[g].closed) tt_rp_stop(p, used.from, "cannot refer to an open group");
        tt_rp_check_behind(p, g);
        tt_rp_add(p, out, (tt_rp_node){.op = TT_RP_GROUPREF, .low = g});
        return false;
    }
    tt_rp_token t = tt_rp_need(p);
    tt_rp_quote(p, t.at - 2, "unknown extension ?P", t.at, t.at + t.width);
    return false;
}

static void tt_rp_look(tt_rp *p, tt_rp_seq *out, tt_rp_token t, int64_t start, bool verbose, int depth) {
    int64_t before = p->behind;
    bool back = tt_rp_is(p, t, '<');
    if (back) t = tt_rp_need(p);
    if (!tt_rp_is(p, t, '=') && !tt_rp_is(p, t, '!')) {
        tt_rp_quote(p, t.at - 2, "unknown extension ?<", t.at, t.at + t.width);
        return;
    }
    if (back && before < 0) p->behind = p->ngroups;
    tt_rp_node made = {.op = TT_RP_LOOK, .kind = tt_rp_is(p, t, '!'), .low = back};
    made.body = tt_rp_branches(p, verbose, depth);
    p->behind = before;
    tt_rp_close(p, start);
    if (TT_PYTHON >= 313 && made.kind && !made.body.count) made = (tt_rp_node){.op = TT_RP_FAILURE};
    tt_rp_add(p, out, made);
}

static int64_t tt_rp_numbered(tt_rp *p, tt_rp_name name) {
    int64_t group = 0, from = name.from;
    for (int64_t k = name.from; k < name.to; k++) {
        group = 10 * group + (int64_t)p->in[k] - '0';
        if (group > TT_RP_HUGE) group = TT_RP_HUGE;
    }
    while (from < name.to && p->in[from] == '0') from++;
    if (!group) tt_rp_stop(p, name.from, "bad group number");
    if (group >= TT_RP_MAXGROUPS) tt_rp_quote(p, name.from, "invalid group reference ", from, name.to);
    p->uses = tt_rx_grow(p->uses, &p->capuses, p->nuses + 1, (int64_t)sizeof(tt_rp_use));
    p->uses[p->nuses++] = (tt_rp_use){group, name.from};
    return group;
}

static void tt_rp_conditional(tt_rp *p, tt_rp_seq *out, int64_t start, bool verbose, int depth) {
    tt_rp_name name = tt_rp_until(p, ')');
    bool number = true;
    for (int64_t k = name.from; k < name.to; k++) number = number && p->in[k] >= '0' && p->in[k] <= '9';
    tt_rp_node made = {.op = TT_RP_COND};
    made.low = number ? tt_rp_numbered(p, name) : tt_rp_known(p, name);
    tt_rp_check_behind(p, made.low);
    made.body = tt_rp_items(p, verbose, depth + 1, false);
    if (tt_rp_match(p, '|')) {
        made.kind = 1;
        made.other = tt_rp_items(p, verbose, depth + 1, false);
        if (tt_rp_is(p, tt_rp_next(p), '|'))
            tt_rp_stop(p, tt_rp_tell(p), "conditional backref with more than two branches");
    }
    tt_rp_close(p, start);
    tt_rp_add(p, out, made);
}

static void tt_rp_body(tt_rp *p, tt_rp_seq *out, tt_rp_node made, int64_t start, bool verbose, int depth) {
    made.body = tt_rp_branches(p, (verbose || (made.add & TT_RP_X)) && !(made.removed & TT_RP_X), depth);
    tt_rp_close(p, start);
    if (made.low && !p->failed) {
        p->groups[made.low].width = tt_rp_measure(p, made.body);
        p->groups[made.low].closed = true;
    }
    tt_rp_add(p, out, made);
}

static bool tt_rp_group_form(tt_rp *p, tt_rp_seq *out, bool verbose, int depth, bool first) {
    int64_t start = tt_rp_tell(p) - 1;
    tt_rp_node made = {.op = TT_RP_GROUP};
    tt_rp_name name = {0};
    tt_rp_token t = {0};
    bool options = tt_rp_match(p, '?');
    if (options) t = tt_rp_need(p);
    if (p->failed) return verbose;
    switch (tt_rp_char(p, t)) {
    case 'P':
        if (!tt_rp_python_form(p, out, &name)) return verbose;
        options = false;
        break;
    case ':': break;
    case '>': made.op = TT_RP_ATOMIC; break;
    case '#': tt_rp_comment(p, start); return verbose;
    case '=':
    case '!':
    case '<': tt_rp_look(p, out, t, start, verbose, depth); return verbose;
    case '(': tt_rp_conditional(p, out, start, verbose, depth); return verbose;
    default:
        if (!options) break;
        if (TT_PYTHON < 313 && tt_rp_is(p, t, 't')) tt_rp_not_a_flag(p, t, "");
        if (!tt_rp_flag(p, t) && !tt_rp_is(p, t, '-'))
            tt_rp_quote(p, t.at - 1, "unknown extension ?", t.at, t.at + t.width);
        if (!p->failed && tt_rp_global_flags(p, t, &made)) {
            if (!first || out->count)
                tt_rp_stop(p, start, "global flags not at the start of the expression");
            return p->flags & TT_RP_X;
        }
    }
    if (p->failed) return verbose;
    if (!options) made.low = tt_rp_open(p, name);
    tt_rp_body(p, out, made, start, verbose, depth);
    return verbose;
}

static bool tt_rp_skipped(tt_rp *p, uint32_t c) {
    if (c < 0x80 && tt_isspace((int)c)) return true;
    if (c != '#') return false;
    tt_rp_token t = tt_rp_get(p);
    while (t.width && !tt_rp_is(p, t, '\n')) t = tt_rp_get(p);
    return true;
}

static tt_rp_seq tt_rp_unwrapped(tt_rp *p, tt_rp_seq s) {
    tt_rp_seq out = {0};
    for (int32_t k = s.first, next; k; k = next) {
        tt_rp_node node = p->nodes[k];
        next = node.next;
        if (node.op == TT_RP_GROUP && !node.low && !node.add && !node.removed) tt_rp_splice(p, &out, node.body);
        else tt_rp_link(p, &out, k);
    }
    return out;
}

static tt_rp_seq tt_rp_items(tt_rp *p, bool verbose, int depth, bool first) {
    tt_rp_seq out = {0};
    if (depth > TT_RP_DEPTH + 1) tt_rp_stop(p, tt_rp_tell(p), "a pattern nested more than 250 deep is not supported");
    while (p->width && !tt_rp_is(p, tt_rp_next(p), '|') && !tt_rp_is(p, tt_rp_next(p), ')')) {
        tt_rp_token t = tt_rp_get(p);
        uint32_t c = p->in[t.at];
        if (verbose && t.width == 1 && tt_rp_skipped(p, c)) continue;
        switch (c) {
        case '\\': tt_rp_escape(p, &out, t); break;
        case '[': tt_rp_class(p, &out); break;
        case '(': verbose = tt_rp_group_form(p, &out, verbose, depth, first); break;
        case '*':
        case '+':
        case '?':
        case '{': tt_rp_repeat(p, &out, c); break;
        case '.': tt_rp_add(p, &out, (tt_rp_node){.op = TT_RP_ANY}); break;
        case '^': tt_rp_add(p, &out, (tt_rp_node){.op = TT_RP_AT, .low = TT_RP_START}); break;
        case '$': tt_rp_add(p, &out, (tt_rp_node){.op = TT_RP_AT, .low = TT_RP_STOP}); break;
        default: tt_rp_add(p, &out, tt_rp_one(c));
        }
    }
    return tt_rp_unwrapped(p, out);
}

static bool tt_rp_equal(const tt_rp *p, int32_t a, int32_t b) {
    const tt_rp_node *x = &p->nodes[a], *y = &p->nodes[b];
    bool same = x->op == y->op && x->op < TT_RP_ARM && x->low == y->low && x->high == y->high && x->kind == y->kind;
    if (!same || x->body.count != y->body.count) return false;
    int32_t other = y->body.first;
    TT_RP_EACH(k, p, x->body) {
        if (!tt_rp_equal(p, k, other)) return false;
        other = p->nodes[other].next;
    }
    return true;
}

static int32_t tt_rp_shared_start(const tt_rp *p, tt_rp_seq arms) {
    int32_t start = p->nodes[arms.first].body.first;
    TT_RP_EACH(k, p, arms) {
        tt_rp_seq body = p->nodes[k].body;
        if (!body.count || !tt_rp_equal(p, start, body.first)) return 0;
    }
    return start;
}

static void tt_rp_take_start(tt_rp *p, tt_rp_seq arms, tt_rp_seq *out, int32_t start) {
    TT_RP_EACH(k, p, arms) {
        tt_rp_seq *body = &p->nodes[k].body;
        body->first = p->nodes[body->first].next;
        if (--body->count == 0) body->last = 0;
    }
    tt_rp_link(p, out, start);
}

static bool tt_rp_all_sets(const tt_rp *p, tt_rp_seq arms) {
    TT_RP_EACH(k, p, arms) {
        tt_rp_seq body = p->nodes[k].body;
        const tt_rp_node *only = &p->nodes[body.first];
        if (body.count != 1 || !(only->op == TT_RP_LITERAL || (only->op == TT_RP_IN && !only->kind))) return false;
    }
    return true;
}

static tt_rp_seq tt_rp_branches(tt_rp *p, bool verbose, int depth) {
    tt_rp_seq arms = {0}, out = {0}, set = {0};
    do {
        if (depth == 0 && arms.count) verbose = p->flags & TT_RP_X;
        tt_rp_seq body = tt_rp_items(p, verbose, depth + 1, depth == 0 && !arms.count);
        tt_rp_add(p, &arms, (tt_rp_node){.op = TT_RP_ARM, .body = body});
    } while (tt_rp_match(p, '|'));
    if (arms.count == 1 || p->failed) return p->nodes[arms.first].body;
    for (int32_t start; (start = tt_rp_shared_start(p, arms));) tt_rp_take_start(p, arms, &out, start);
    if (!tt_rp_all_sets(p, arms)) {
        tt_rp_add(p, &out, (tt_rp_node){.op = TT_RP_BRANCH, .body = arms});
        return out;
    }
    TT_RP_EACH(k, p, arms) {
        int32_t only = p->nodes[k].body.first;
        if (p->nodes[only].op == TT_RP_IN) tt_rp_splice(p, &set, p->nodes[only].body);
        else tt_rp_link(p, &set, only);
    }
    set = tt_rp_unique(p, set);
    tt_rp_add(p, &out, (tt_rp_node){.op = TT_RP_IN, .body = set});
    return out;
}

static void tt_rp_fix_flags(tt_rp *p) {
    if (p->flags & TT_RP_L) tt_rp_raise(p, TT_VALUE_ERROR, "cannot use LOCALE flag with a str pattern");
    if (!(p->flags & TT_RP_A)) p->flags |= TT_RP_U;
    else if (p->flags & TT_RP_U) tt_rp_raise(p, TT_VALUE_ERROR, "ASCII and UNICODE flags are incompatible");
}

static tt_rp_seq tt_rp_parse(tt_rp *p, int64_t bytes) {
    p->in = tt_rx_decode(p->text, bytes, &p->n);
    tt_rp_make(p, (tt_rp_node){0});
    tt_rp_open(p, (tt_rp_name){0});
    if (p->n > TT_RP_LONGEST) tt_rp_stop(p, -1, "a pattern longer than 100000 characters is not supported");
    if (p->flags & ~(int64_t)TT_RP_KNOWN) tt_rp_stop(p, -1, "the supported flags are I, M, S, X, A and U");
    tt_rp_advance(p);
    tt_rp_seq parsed = tt_rp_branches(p, p->flags & TT_RP_X, 0);
    tt_rp_fix_flags(p);
    if (p->width) tt_rp_stop(p, tt_rp_tell(p), "unbalanced parenthesis");
    for (int64_t k = 0; k < p->nuses; k++)
        if (p->uses[k].group >= p->ngroups) tt_rp_missing_group(p, p->uses[k].at, p->uses[k].group);
    return parsed;
}

static void tt_rp_release(tt_rp *p) {
    tt_free(p->in);
    tt_free(p->nodes);
    tt_free(p->groups);
    tt_free(p->uses);
    tt_free(p->why.ptr);
}

#endif
