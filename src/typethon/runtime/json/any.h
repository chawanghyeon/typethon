typedef enum {
    TT_JSON_NULL, TT_JSON_BOOL, TT_JSON_INT, TT_JSON_FLOAT, TT_JSON_STR, TT_JSON_LIST, TT_JSON_OBJECT, TT_JSON_KEPT,
    TT_JSON_UUID, TT_ANY_GONE
} tt_json_kind;

typedef struct tt_json tt_json;
typedef struct tt_any_block tt_any_block;

struct tt_json {
    tt_json_kind kind;
    bool big, held, tuple, attributes;
    union { bool b; int64_t i; double f; };
    union { const char *ptr; tt_json *items; tt_any_block *block; };
    tt_json *names;
    int64_t len;
};

typedef struct {
    int64_t refs, len;
    char data[];
} tt_any_text;

typedef union tt_JsonTree {
    struct { uint8_t kind, size; char near[14]; };
    struct {
        uint64_t head;
        union { bool b; int64_t i; double f; tt_any_text *text; tt_any_block *block; };
    };
} tt_JsonTree;

struct tt_any_block {
    int64_t refs, len, cap, gone, slots, depth;
    tt_JsonTree items[];
};

enum { TT_ANY_NEAR = 13, TT_ANY_FAR = 255, TT_ANY_SCANNED = 8, TT_ANY_TUPLE = 1, TT_ANY_ATTRIBUTES = 2 };
enum { TT_KEPT_REPR, TT_KEPT_STR, TT_KEPT_JSON, TT_KEPT_NAME, TT_KEPT_TRAITS, TT_KEPT_CLASS, TT_KEPT_PARTS };
enum { TT_KEPT_WRITES = 1, TT_KEPT_STANDS = 2, TT_KEPT_LOOSE = 4, TT_KEPT_FALSY = 8, TT_KEPT_LENT = 16 };

static bool tt_any_nested(const tt_JsonTree *v) { return v->kind >= TT_JSON_LIST && v->kind <= TT_JSON_KEPT; }

static tt_JsonTree tt_any_string(tt_json_kind kind, const char *p, int64_t n) {
    tt_JsonTree v = {.kind = (uint8_t)kind};
    if (n <= TT_ANY_NEAR && kind == TT_JSON_STR) {
        v.size = (uint8_t)n;
        if (n) memcpy(v.near, p, (size_t)n);
        return v;
    }
    v.size = TT_ANY_FAR;
    v.text = tt_alloc((size_t)tt_size((int64_t)sizeof(tt_any_text) + 1, 1, n));
    v.text->refs = 1;
    v.text->len = n;
    if (n) memcpy(v.text->data, p, (size_t)n);
    v.text->data[n] = '\0';
    return v;
}

static const char *tt_any_chars(const tt_JsonTree *v, int64_t *n) {
    *n = v->size == TT_ANY_FAR ? v->text->len : v->size;
    return v->size == TT_ANY_FAR ? v->text->data : v->near;
}

static tt_str tt_any_str(const tt_JsonTree *v) {
    int64_t n;
    const char *p = tt_any_chars(v, &n);
    return tt_str_new(p, n);
}

static tt_JsonTree tt_any_tupled(tt_JsonTree list) {
    list.size = TT_ANY_TUPLE;
    return list;
}

static tt_JsonTree tt_any_text_of(tt_str *s) { return tt_any_string(TT_JSON_STR, s->ptr, s->len); }

static tt_JsonTree tt_any_int(int64_t i) { return (tt_JsonTree){.head = TT_JSON_INT, .i = i}; }

static tt_JsonTree tt_any_float(double f) { return (tt_JsonTree){.head = TT_JSON_FLOAT, .f = f}; }

static tt_JsonTree tt_any_bool(bool b) { return (tt_JsonTree){.head = TT_JSON_BOOL, .i = b}; }

static tt_JsonTree tt_copy_JsonTree(const tt_JsonTree *v) {
    if (tt_any_nested(v)) v->block->refs++;
    else if (v->size == TT_ANY_FAR) v->text->refs++;
    return *v;
}

static void tt_drop_JsonTree(tt_JsonTree *v) {
    if (!tt_any_nested(v)) {
        if (v->size == TT_ANY_FAR && --v->text->refs == 0) tt_free(v->text);
        return;
    }
    tt_any_block *b = v->block;
    if (--b->refs) return;
    int64_t held = v->kind == TT_JSON_OBJECT ? 2 * b->len : b->len;
    for (int64_t i = 0; i < held; i++) tt_drop_JsonTree(&b->items[i]);
    tt_free(b);
}

static bool tt_any_same_text(const tt_JsonTree *a, const tt_JsonTree *b) {
    if (a->size != TT_ANY_FAR || b->size != TT_ANY_FAR) return a->head == b->head && a->i == b->i;
    if (a->kind != b->kind || a->text->len != b->text->len) return false;
    return memcmp(a->text->data, b->text->data, (size_t)a->text->len) == 0;
}

static int32_t *tt_any_index(const tt_any_block *b) { return (int32_t *)(void *)(b->items + 2 * b->cap); }

static uint64_t tt_any_hash(const tt_JsonTree *key) {
    int64_t n = (int64_t)sizeof key->i;
    const char *p = (const char *)&key->i;
    if (key->kind == TT_JSON_STR || key->size == TT_ANY_FAR) p = tt_any_chars(key, &n);
    tt_str text = {(char *)p, n, 0};
    return tt_hash_str(&text);
}

static int64_t tt_any_slot(const tt_any_block *b, const tt_JsonTree *key, int64_t *empty) {
    const int32_t *index = tt_any_index(b);
    int64_t at = (int64_t)(tt_any_hash(key) & (uint64_t)(b->slots - 1));
    for (; index[at] != -1; at = (at + 1) & (b->slots - 1))
        if (index[at] >= 0 && tt_any_same_text(&b->items[2 * (int64_t)index[at]], key)) return at;
    if (empty) *empty = at;
    return -1;
}

static int64_t tt_any_find(const tt_any_block *b, const tt_JsonTree *key) {
    if (b->slots) {
        int64_t at = tt_any_slot(b, key, NULL);
        return at < 0 ? -1 : tt_any_index(b)[at];
    }
    for (int64_t i = 0; i < b->len; i++)
        if (tt_any_same_text(&b->items[2 * i], key)) return i;
    return -1;
}

static int64_t tt_any_number(const tt_any_block *b, int64_t i) {
    tt_JsonTree whole = tt_any_int(i), truth = tt_any_bool(i == 1);
    int64_t at = tt_any_find(b, &whole);
    return at < 0 && (i == 0 || i == 1) ? tt_any_find(b, &truth) : at;
}

static int64_t tt_any_find_key(const tt_any_block *b, const tt_JsonTree *key) {
    if (key->kind == TT_JSON_KEPT && key->block->len == TT_KEPT_PARTS) {
        const tt_JsonTree *parts = key->block->items;
        return parts[TT_KEPT_TRAITS].i & TT_KEPT_WRITES ? tt_any_find_key(b, &parts[TT_KEPT_JSON]) : -1;
    }
    if (key->kind == TT_JSON_FLOAT) {
        bool whole = key->f == floor(key->f) && fabs(key->f) < 9.0e18;
        return whole ? tt_any_number(b, (int64_t)key->f) : -1;
    }
    bool number = (key->kind == TT_JSON_BOOL || key->kind == TT_JSON_INT) && key->size != TT_ANY_FAR;
    return number ? tt_any_number(b, key->i) : tt_any_find(b, key);
}

static tt_any_block *tt_any_sized(tt_any_block *old, int64_t cap, int64_t width) {
    int64_t slots = width == 2 && cap > TT_ANY_SCANNED ? tt_grown(0, tt_size(0, cap, 2), 16) : 0;
    if (slots > INT32_MAX) tt_out_of_memory();
    int64_t items = tt_size((int64_t)sizeof(tt_any_block), cap, width * (int64_t)sizeof(tt_JsonTree));
    tt_any_block *b = tt_realloc(old, (size_t)tt_size(items, slots, (int64_t)sizeof(int32_t)));
    if (!old) *b = (tt_any_block){.refs = 1};
    b->cap = cap;
    b->slots = slots;
    return b;
}

static void tt_any_reindex(tt_any_block *b) {
    if (!b->slots) return;
    int32_t *index = tt_any_index(b);
    memset(index, 0xff, (size_t)b->slots * sizeof *index);
    for (int64_t i = 0, at = 0; i < b->len; i++)
        if (tt_any_slot(b, &b->items[2 * i], &at) < 0) index[at] = (int32_t)i;
}

static void tt_any_settle(tt_any_block *b) {
    int64_t kept = 0;
    if (!b->gone) return;
    for (int64_t i = 0; i < b->len; i++) {
        if (b->items[2 * i].kind == TT_ANY_GONE) continue;
        memmove(&b->items[2 * kept++], &b->items[2 * i], 2 * sizeof(tt_JsonTree));
    }
    b->len = kept;
    b->gone = 0;
    tt_any_reindex(b);
}

static void tt_any_deepen(tt_any_block *b, const tt_JsonTree *item) {
    if (tt_any_nested(item) && item->block->depth >= b->depth) b->depth = item->block->depth + 1;
}

static tt_JsonTree tt_any_room(tt_json_kind kind, int64_t n) {
    tt_JsonTree v = {.head = kind};
    v.block = tt_any_sized(NULL, n, kind == TT_JSON_OBJECT ? 2 : 1);
    if (v.block->slots) memset(tt_any_index(v.block), 0xff, (size_t)v.block->slots * sizeof(int32_t));
    return v;
}

static void tt_any_put(tt_JsonTree *at, tt_JsonTree item) {
    tt_drop_JsonTree(at);
    *at = item;
}

static void tt_any_enter(tt_any_block *b, tt_JsonTree key, tt_JsonTree item) {
    int64_t at = 0, found = b->slots ? tt_any_slot(b, &key, &at) : tt_any_find(b, &key);
    if (b->slots && found >= 0) found = tt_any_index(b)[found];
    if (found >= 0) {
        tt_drop_JsonTree(&key);
        tt_any_put(&b->items[2 * found + 1], item);
    } else {
        if (b->slots) tt_any_index(b)[at] = (int32_t)b->len;
        b->items[2 * b->len] = key;
        b->items[2 * b->len++ + 1] = item;
    }
    tt_any_deepen(b, &item);
}

static void tt_any_push(tt_any_block *b, tt_JsonTree item) {
    b->items[b->len++] = item;
    tt_any_deepen(b, &item);
}

static tt_JsonTree tt_any_listed(tt_json_kind kind, const tt_JsonTree *items, int64_t n) {
    tt_JsonTree v = tt_any_room(kind, n);
    for (int64_t i = 0; i < n; i++) tt_any_push(v.block, items[i]);
    return v;
}

static tt_JsonTree tt_any_keyed(const tt_JsonTree *pairs, int64_t n) {
    tt_JsonTree v = tt_any_room(TT_JSON_OBJECT, n);
    for (int64_t i = 0; i < n; i++) tt_any_enter(v.block, pairs[2 * i], pairs[2 * i + 1]);
    return v;
}

static tt_any_block *tt_any_owned(tt_JsonTree *v) {
    tt_any_block *old = v->block;
    int64_t width = v->kind == TT_JSON_OBJECT ? 2 : 1;
    if (width == 2) tt_any_settle(old);
    if (old->refs == 1) return old;
    tt_any_block *b = tt_any_sized(NULL, old->cap, width);
    b->len = old->len;
    b->depth = old->depth;
    for (int64_t i = 0; i < width * old->len; i++) b->items[i] = tt_copy_JsonTree(&old->items[i]);
    tt_any_reindex(b);
    old->refs--;
    return v->block = b;
}

static void tt_any_append(tt_JsonTree *v, tt_JsonTree item) {
    tt_any_block *b = tt_any_owned(v);
    if (b->len == b->cap) b = v->block = tt_any_sized(b, tt_grown(b->cap, b->len + 1, 4), 1);
    tt_any_push(b, item);
}

static tt_any_block *tt_any_alone(tt_JsonTree *v) { return v->block->refs == 1 ? v->block : tt_any_owned(v); }

static void tt_any_set(tt_JsonTree *v, const tt_JsonTree *key, tt_JsonTree item) {
    tt_any_block *b = tt_any_alone(v);
    if (b->len == b->cap && tt_any_find(b, key) < 0) {
        tt_any_settle(b);
        if (b->len == b->cap) {
            b = v->block = tt_any_sized(b, tt_grown(b->cap, b->len + 1, 4), 2);
            tt_any_reindex(b);
        }
    }
    tt_any_enter(b, tt_copy_JsonTree(key), item);
}

static void tt_any_unset(tt_JsonTree *v, const tt_JsonTree *key) {
    tt_any_block *b = tt_any_alone(v);
    int64_t found = tt_any_find(b, key);
    if (b->slots) tt_any_index(b)[tt_any_slot(b, key, NULL)] = -2;
    for (int side = 0; side < 2; side++) tt_any_put(&b->items[2 * found + side], (tt_JsonTree){.head = TT_ANY_GONE});
    b->gone++;
}

static void tt_any_replace(tt_JsonTree *v, int64_t at, tt_JsonTree item) {
    tt_any_block *b = tt_any_owned(v);
    tt_any_put(&b->items[at], item);
    tt_any_deepen(b, &item);
}

static void tt_any_remove(tt_JsonTree *v, int64_t at) {
    tt_any_block *b = tt_any_owned(v);
    tt_drop_JsonTree(&b->items[at]);
    b->len--;
    memmove(&b->items[at], &b->items[at + 1], (size_t)(b->len - at) * sizeof(tt_JsonTree));
}

static tt_json tt_any_seen(const tt_JsonTree *v) {
    tt_json n = {.kind = (tt_json_kind)v->kind};
    if (tt_any_nested(v)) {
        if (v->kind == TT_JSON_OBJECT) tt_any_settle(v->block);
        n.held = true;
        n.tuple = v->kind == TT_JSON_LIST && v->size == TT_ANY_TUPLE;
        n.attributes = v->kind == TT_JSON_OBJECT && v->size == TT_ANY_ATTRIBUTES;
        n.block = v->block;
        n.len = v->block->len;
    } else if (v->kind == TT_JSON_STR || v->size == TT_ANY_FAR) {
        n.ptr = tt_any_chars(v, &n.len);
        n.big = v->kind == TT_JSON_INT;
    } else {
        n.i = v->i;
    }
    return n;
}

static tt_json tt_json_at(const tt_json *n, int64_t i) {
    if (!n->held) return n->items[i];
    return tt_any_seen(&n->block->items[n->kind == TT_JSON_OBJECT ? 2 * i + 1 : i]);
}

static tt_json tt_json_name(const tt_json *n, int64_t i) {
    if (n->kind != TT_JSON_OBJECT) return (tt_json){0};
    return n->held ? tt_any_seen(&n->block->items[2 * i]) : n->names[i];
}

static bool tt_json_named_as(const tt_json *name, const char *key, int64_t n) {
    return name->kind == TT_JSON_STR && name->len == n && memcmp(name->ptr, key, (size_t)n) == 0;
}

static bool tt_json_find(const tt_json *obj, const char *key, int64_t n, tt_json *found) {
    int64_t at = 0;
    if (obj->held) {
        tt_JsonTree name = tt_any_string(TT_JSON_STR, key, n);
        at = tt_any_find(obj->block, &name);
        tt_drop_JsonTree(&name);
    } else {
        while (at < obj->len && !tt_json_named_as(&obj->names[at], key, n)) at++;
        if (at == obj->len) at = -1;
    }
    if (at >= 0 && found) *found = tt_json_at(obj, at);
    return at >= 0;
}

static bool tt_json_typed(const tt_json *n) { return n->kind == TT_JSON_KEPT && n->len == TT_KEPT_PARTS; }

static int64_t tt_json_traits(const tt_json *n) {
    if (!tt_json_typed(n)) return 0;
    tt_json traits = tt_json_at(n, TT_KEPT_TRAITS);
    return traits.i;
}

static tt_json *tt_json_get(const tt_json *obj, const char *key, int64_t n) {
    for (int64_t i = 0; i < obj->len; i++)
        if (tt_json_named_as(&obj->names[i], key, n)) return &obj->items[i];
    return NULL;
}

static void tt_json_front(tt_json *obj, const char *const *keys, int64_t count) {
    int64_t n = 0;
    for (int64_t k = 0; k < count; k++) {
        int64_t len = (int64_t)strlen(keys[k]);
        for (int64_t i = n; i < obj->len; i++) {
            if (obj->names[i].len != len || memcmp(obj->names[i].ptr, keys[k], (size_t)len) != 0) continue;
            tt_json name = obj->names[i], item = obj->items[i];
            memmove(&obj->names[n + 1], &obj->names[n], (size_t)(i - n) * sizeof(tt_json));
            memmove(&obj->items[n + 1], &obj->items[n], (size_t)(i - n) * sizeof(tt_json));
            obj->names[n] = name;
            obj->items[n++] = item;
            break;
        }
    }
}

static tt_JsonTree tt_any_whole(const tt_json *n) {
    tt_JsonTree v = {.head = n->kind, .block = n->block};
    return n->tuple ? tt_any_tupled(v) : v;
}

static tt_JsonTree tt_any_of(const tt_json *n) {
    if (n->kind == TT_JSON_STR || n->big) return tt_any_string(n->kind, n->ptr, n->len);
    bool object = n->kind == TT_JSON_OBJECT;
    if (n->kind == TT_JSON_BOOL) return tt_any_bool(n->b);
    if (n->kind < TT_JSON_LIST) return (tt_JsonTree){.head = n->kind, .i = n->i};
    if (n->held) {
        n->block->refs++;
        return tt_any_whole(n);
    }
    int64_t width = object ? 2 : 1;
    tt_JsonTree *items = tt_alloc((size_t)tt_size(0, n->len, width * (int64_t)sizeof *items));
    for (int64_t i = 0; i < n->len; i++) {
        if (object) items[2 * i] = tt_any_of(&n->names[i]);
        items[width * i + width - 1] = tt_any_of(&n->items[i]);
    }
    tt_JsonTree made = object ? tt_any_keyed(items, n->len) : tt_any_listed(n->kind, items, n->len);
    tt_free(items);
    return made;
}

static tt_json tt_json_class(const tt_json *n) { return tt_json_at(n, TT_KEPT_NAME); }

static bool tt_json_entry(const tt_json *obj, const tt_json *key, tt_json *found) {
    tt_JsonTree name = tt_any_of(key);
    int64_t at = tt_any_find_key(obj->block, &name);
    tt_drop_JsonTree(&name);
    if (at < 0) return false;
    if (found) *found = tt_json_at(obj, at);
    return true;
}
