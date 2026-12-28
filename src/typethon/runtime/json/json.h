#ifndef TT_ERROR_DETAILS
#define TT_ERROR_DETAILS 0
#endif

typedef struct tt_json_block tt_json_block;
struct tt_json_block {
    tt_json_block *next;
    size_t used, cap;
    char data[];
};

enum {
    TT_JE_NONE, TT_JE_EOF_LIST, TT_JE_EOF_OBJECT, TT_JE_EOF_STRING, TT_JE_EOF_VALUE, TT_JE_COLON, TT_JE_LIST_END,
    TT_JE_OBJECT_END, TT_JE_IDENT, TT_JE_VALUE, TT_JE_ESCAPE, TT_JE_NUMBER, TT_JE_RANGE, TT_JE_CODE_POINT,
    TT_JE_CONTROL, TT_JE_KEY, TT_JE_LEADING, TT_JE_TRAILING_COMMA, TT_JE_TRAILING, TT_JE_HEX_END, TT_JE_DEPTH,
    TT_JE_PY_VALUE, TT_JE_PY_KEY, TT_JE_PY_COLON, TT_JE_PY_COMMA, TT_JE_PY_EXTRA, TT_JE_PY_UNTERMINATED,
    TT_JE_PY_CONTROL, TT_JE_PY_ESCAPE, TT_JE_PY_UNICODE, TT_JE_PY_TRAILING_LIST, TT_JE_PY_TRAILING_OBJECT, TT_JE_BODY
};

static const char *const tt_json_messages[] = {
    [TT_JE_NONE] = "",
    [TT_JE_EOF_LIST] = "EOF while parsing a list",
    [TT_JE_EOF_OBJECT] = "EOF while parsing an object",
    [TT_JE_EOF_STRING] = "EOF while parsing a string",
    [TT_JE_EOF_VALUE] = "EOF while parsing a value",
    [TT_JE_COLON] = "expected `:`",
    [TT_JE_LIST_END] = "expected `,` or `]`",
    [TT_JE_OBJECT_END] = "expected `,` or `}`",
    [TT_JE_IDENT] = "expected ident",
    [TT_JE_VALUE] = "expected value",
    [TT_JE_ESCAPE] = "invalid escape",
    [TT_JE_NUMBER] = "invalid number",
    [TT_JE_RANGE] = "number out of range",
    [TT_JE_CODE_POINT] = "invalid unicode code point",
    [TT_JE_CONTROL] = "control character (\\u0000-\\u001F) found while parsing a string",
    [TT_JE_KEY] = "key must be a string",
    [TT_JE_LEADING] = "lone leading surrogate in hex escape",
    [TT_JE_TRAILING_COMMA] = "trailing comma",
    [TT_JE_TRAILING] = "trailing characters",
    [TT_JE_HEX_END] = "unexpected end of hex escape",
    [TT_JE_DEPTH] = "recursion limit exceeded",
    [TT_JE_PY_VALUE] = "Expecting value",
    [TT_JE_PY_KEY] = "Expecting property name enclosed in double quotes",
    [TT_JE_PY_COLON] = "Expecting ':' delimiter",
    [TT_JE_PY_COMMA] = "Expecting ',' delimiter",
    [TT_JE_PY_EXTRA] = "Extra data",
    [TT_JE_PY_UNTERMINATED] = "Unterminated string starting at",
    [TT_JE_PY_CONTROL] = "Invalid control character at",
    [TT_JE_PY_ESCAPE] = "Invalid \\escape",
    [TT_JE_PY_UNICODE] = "Invalid \\uXXXX escape",
    [TT_JE_PY_TRAILING_LIST] = "Illegal trailing comma before end of array",
    [TT_JE_PY_TRAILING_OBJECT] = "Illegal trailing comma before end of object",
    [TT_JE_BODY] = "the body is not text json.loads can read",
};

typedef struct {
    tt_json_block *blocks;
    tt_json *root;
    tt_JsonTree *kept;
    const char *text;
    int64_t text_len;
    bool python;
    int code;
    int64_t at;
} tt_json_doc;

static void *tt_json_new(tt_json_doc *d, size_t n) {
    n = (n + 7) & ~(size_t)7;
    tt_json_block *b = d->blocks;
    if (!b || b->cap - b->used < n) {
        size_t next = !b ? 4096 : b->cap >= 32768 ? 65536 : b->cap * 2, cap = n > next ? n : next;
        b = tt_alloc((size_t)tt_size((int64_t)sizeof(tt_json_block), 1, (int64_t)cap));
        b->next = d->blocks;
        b->used = 0;
        b->cap = cap;
        d->blocks = b;
    }
    void *p = b->data + b->used;
    b->used += n;
    return p;
}

static void tt_json_free(tt_json_doc *d) {
    if (d->kept) tt_drop_JsonTree(d->kept);
    for (tt_json_block *b = d->blocks, *next; b; b = next) {
        next = b->next;
        tt_free(b);
    }
    d->blocks = NULL;
    d->root = NULL;
    d->kept = NULL;
}

typedef struct {
    tt_json_doc *doc;
    const char *s;
    int64_t n, i, quote;
    tt_json *vals, *keys;
    int64_t vtop, vcap, ktop, kcap;
    tt_JsonTree *trees;
    int64_t ttop, tcap;
    int depth, limit;
    bool hold;
} tt_jp;

static bool tt_jp_err(tt_jp *p, int jcode, int64_t jat, int pcode, int64_t pat) {
    bool py = p->doc->python;
    p->doc->code = py ? pcode : jcode;
    p->doc->at = py ? pat : jat;
    return false;
}

static bool tt_jp_fail(tt_jp *p, int jcode, int pcode, int64_t at) { return tt_jp_err(p, jcode, at, pcode, at); }

static void tt_jp_space(tt_jp *p) {
    while (p->i < p->n && (p->s[p->i] == ' ' || p->s[p->i] == '\n' || p->s[p->i] == '\r' || p->s[p->i] == '\t')) p->i++;
}

static void tt_jp_push(tt_json **stack, int64_t *top, int64_t *cap, const tt_json *node) {
    if (*top == *cap) {
        *cap = tt_grown(*cap, *top + 1, 16);
        *stack = tt_realloc(*stack, (size_t)tt_size(0, *cap, (int64_t)sizeof(tt_json)));
    }
    (*stack)[(*top)++] = *node;
}

static int64_t tt_json_utf8_length(const unsigned char *p, int64_t avail) {
    unsigned char c = p[0];
    if (c < 0x80) return 1;
    int64_t need = c >= 0xF0 ? 4 : c >= 0xE0 ? 3 : c >= 0xC2 ? 2 : 0;
    if (!need || c > 0xF4 || need > avail) return 0;
    for (int64_t k = 1; k < need; k++)
        if ((p[k] & 0xC0) != 0x80) return 0;
    if ((c == 0xE0 && p[1] < 0xA0) || (c == 0xED && p[1] >= 0xA0)) return 0;
    if ((c == 0xF0 && p[1] < 0x90) || (c == 0xF4 && p[1] >= 0x90)) return 0;
    return need;
}

static int tt_json_utf8_put(char *buf, uint32_t cp) {
    if (cp < 0x80) {
        buf[0] = (char)cp;
        return 1;
    }
    if (cp < 0x800) {
        buf[0] = (char)(0xC0 | (cp >> 6));
        buf[1] = (char)(0x80 | (cp & 0x3F));
        return 2;
    }
    if (cp < 0x10000) {
        buf[0] = (char)(0xE0 | (cp >> 12));
        buf[1] = (char)(0x80 | ((cp >> 6) & 0x3F));
        buf[2] = (char)(0x80 | (cp & 0x3F));
        return 3;
    }
    buf[0] = (char)(0xF0 | (cp >> 18));
    buf[1] = (char)(0x80 | ((cp >> 12) & 0x3F));
    buf[2] = (char)(0x80 | ((cp >> 6) & 0x3F));
    buf[3] = (char)(0x80 | (cp & 0x3F));
    return 4;
}

static bool tt_jp_hex4(tt_jp *p, int64_t from, int64_t u, uint32_t *v) {
    uint32_t x = 0;
    for (int64_t k = 0; k < 4; k++) {
        if (from + k >= p->n) return tt_jp_err(p, TT_JE_EOF_STRING, p->n, TT_JE_PY_UNICODE, u);
        int d = tt_hex_digit((unsigned char)p->s[from + k]);
        if (d < 0) return tt_jp_err(p, TT_JE_ESCAPE, from + k, TT_JE_PY_UNICODE, u);
        x = x * 16 + (uint32_t)d;
    }
    *v = x;
    return true;
}

static int64_t tt_jp_surrogate(tt_jp *p, int64_t last, uint32_t hi, uint32_t *cp) {
    int64_t u = last - 4;
    if (hi >= 0xDC00) return tt_jp_err(p, TT_JE_LEADING, last, TT_JE_PY_UNICODE, u), -1;
    if (last + 1 >= p->n) return tt_jp_err(p, TT_JE_EOF_STRING, p->n, TT_JE_PY_UNICODE, u), -1;
    if (p->s[last + 1] != '\\') return tt_jp_err(p, TT_JE_HEX_END, last + 1, TT_JE_PY_UNICODE, u), -1;
    if (last + 2 >= p->n) return tt_jp_err(p, TT_JE_EOF_STRING, p->n, TT_JE_PY_UNICODE, u), -1;
    if (p->s[last + 2] != 'u') return tt_jp_err(p, TT_JE_HEX_END, last + 2, TT_JE_PY_UNICODE, u), -1;
    uint32_t lo;
    if (!tt_jp_hex4(p, last + 3, u, &lo)) return -1;
    if (lo < 0xDC00 || lo >= 0xE000) return tt_jp_err(p, TT_JE_LEADING, last + 6, TT_JE_PY_UNICODE, u), -1;
    *cp = 0x10000 + ((hi - 0xD800) << 10) + (lo - 0xDC00);
    return last + 6;
}

static int64_t tt_jp_unicode(tt_jp *p, int64_t i, char *buf, int64_t *w) {
    uint32_t cp;
    if (!tt_jp_hex4(p, i + 2, i + 1, &cp)) return -1;
    int64_t last = i + 5;
    if (cp >= 0xD800 && cp < 0xE000) {
        last = tt_jp_surrogate(p, last, cp, &cp);
        if (last < 0) return -1;
    }
    *w += tt_json_utf8_put(buf + *w, cp);
    return last + 1;
}

static char tt_json_escaped(char c, const char *from, const char *to) {
    const char *hit = c ? strchr(from, c) : NULL;
    return hit ? to[hit - from] : '\0';
}

static int64_t tt_jp_escape(tt_jp *p, int64_t i, char *buf, int64_t *w) {
    if (i + 1 >= p->n) return tt_jp_err(p, TT_JE_EOF_STRING, p->n, TT_JE_PY_UNTERMINATED, p->quote), -1;
    char c = p->s[i + 1];
    if (c == 'u') return tt_jp_unicode(p, i, buf, w);
    char plain = tt_json_escaped(c, "\"\\/bfnrt", "\"\\/\b\f\n\r\t");
    if (!plain) return tt_jp_err(p, TT_JE_ESCAPE, i + 1, TT_JE_PY_ESCAPE, i), -1;
    buf[(*w)++] = plain;
    return i + 2;
}

static bool tt_jp_special(const char *p) {
    uint64_t w = tt_swar_load(p);
    return (tt_swar_has(w, '"') | tt_swar_has(w, '\\') | tt_swar_below(w, 0x20) | (w & tt_swar_fill(0x80))) != 0;
}

static int64_t tt_jp_plain(const char *s, int64_t i, int64_t n) {
    while (i + 8 <= n && !tt_jp_special(s + i)) i += 8;
    while (i < n && (unsigned char)s[i] >= 0x20 && (unsigned char)s[i] < 0x80 && s[i] != '"' && s[i] != '\\') i++;
    return i;
}

static const char *tt_jp_copied(tt_jp *p, int64_t start, int64_t stop) {
    char *text = tt_json_new(p->doc, (size_t)tt_size(1, stop - start, 1));
    memcpy(text, p->s + start, (size_t)(stop - start));
    text[stop - start] = '\0';
    return text;
}

static bool tt_jp_string(tt_jp *p, tt_json *out) {
    int64_t start = p->i + 1, end = start, w = 0, stop = tt_jp_plain(p->s, start, p->n);
    p->quote = p->i;
    if (stop < p->n && p->s[stop] == '"') {
        out->kind = TT_JSON_STR;
        out->ptr = p->hold ? p->s + start : tt_jp_copied(p, start, stop);
        out->len = stop - start;
        p->i = stop + 1;
        return true;
    }
    while (end < p->n && p->s[end] != '"') end += p->s[end] == '\\' ? 2 : 1;
    if (end > p->n) end = p->n;
    char *buf = tt_json_new(p->doc, (size_t)tt_size(1, end - start, 1));
    for (int64_t i = start; i < end;) {
        unsigned char c = (unsigned char)p->s[i];
        if (c < 0x20) return tt_jp_fail(p, TT_JE_CONTROL, TT_JE_PY_CONTROL, i);
        if (c == '\\') {
            i = tt_jp_escape(p, i, buf, &w);
            if (i < 0) return false;
            continue;
        }
        if (c < 0x80) {
            buf[w++] = (char)c;
            i++;
            continue;
        }
        int64_t k = tt_json_utf8_length((const unsigned char *)p->s + i, end - i);
        if (!k) return tt_jp_fail(p, TT_JE_CODE_POINT, TT_JE_BODY, i);
        memcpy(buf + w, p->s + i, (size_t)k);
        w += k;
        i += k;
    }
    if (end >= p->n) return tt_jp_err(p, TT_JE_EOF_STRING, p->n, TT_JE_PY_UNTERMINATED, p->quote);
    buf[w] = '\0';
    out->kind = TT_JSON_STR;
    out->ptr = buf;
    out->len = w;
    p->i = end + 1;
    return true;
}

static double tt_json_strtod(const char *s, int64_t n) {
    char stack[64];
    char *b = n < 64 ? stack : tt_alloc((size_t)tt_size(1, n, 1));
    memcpy(b, s, (size_t)n);
    b[n] = '\0';
    double v = tt_text_float(b);
    if (b != stack) tt_free(b);
    return v;
}

static bool tt_json_digit(const char *s, int64_t i, int64_t n) { return i < n && s[i] >= '0' && s[i] <= '9'; }

static int64_t tt_jp_digits(tt_jp *p, int64_t j) {
    while (tt_json_digit(p->s, j, p->n)) j++;
    return j;
}

static bool tt_json_fits(const char *s, int64_t start, int64_t end, int64_t *out) {
    bool neg = s[start] == '-';
    uint64_t mag = 0;
    bool over = false;
    for (int64_t k = start + neg; k < end; k++) {
        uint64_t d = (uint64_t)(s[k] - '0');
        over = over || mag > (UINT64_MAX - d) / 10;
        if (!over) mag = mag * 10 + d;
    }
    if (over || mag > (neg ? (uint64_t)INT64_MAX + 1 : (uint64_t)INT64_MAX)) return false;
    *out = neg ? (int64_t)(0 - mag) : (int64_t)mag;
    return true;
}

static bool tt_jp_integer(tt_jp *p, tt_json *out, int64_t start, int64_t end) {
    out->kind = TT_JSON_INT;
    if (tt_json_fits(p->s, start, end, &out->i)) return true;
    char *text = tt_json_new(p->doc, (size_t)tt_size(1, end - start, 1));
    memcpy(text, p->s + start, (size_t)(end - start));
    text[end - start] = '\0';
    out->big = true;
    out->ptr = text;
    out->len = end - start;
    return true;
}

static bool tt_jp_fraction(tt_jp *p, int64_t *j, bool *real) {
    if (*j >= p->n || p->s[*j] != '.') return true;
    bool py = p->doc->python;
    if (!py && *j + 1 >= p->n) return tt_jp_fail(p, TT_JE_EOF_VALUE, TT_JE_PY_VALUE, p->n);
    if (!tt_json_digit(p->s, *j + 1, p->n)) return py || tt_jp_fail(p, TT_JE_NUMBER, TT_JE_PY_VALUE, *j + 1);
    *real = true;
    *j = tt_jp_digits(p, *j + 1);
    return true;
}

static bool tt_jp_exponent(tt_jp *p, int64_t *j, bool *real) {
    if (*j >= p->n || (p->s[*j] != 'e' && p->s[*j] != 'E')) return true;
    bool py = p->doc->python;
    int64_t k = *j + 1;
    if (k < p->n && (p->s[k] == '+' || p->s[k] == '-')) k++;
    if (!py && k >= p->n) return tt_jp_fail(p, TT_JE_EOF_VALUE, TT_JE_PY_VALUE, p->n);
    if (!tt_json_digit(p->s, k, p->n)) return py || tt_jp_fail(p, TT_JE_NUMBER, TT_JE_PY_VALUE, k);
    *real = true;
    *j = tt_jp_digits(p, k);
    return true;
}

static bool tt_jp_word(tt_jp *p, tt_json *out, const char *word, tt_json_kind kind) {
    int64_t at = p->i, len = (int64_t)strlen(word);
    for (int64_t k = 1; k < len; k++) {
        if (at + k >= p->n) return tt_jp_err(p, TT_JE_EOF_VALUE, p->n, TT_JE_PY_VALUE, at);
        if (p->s[at + k] != word[k]) return tt_jp_err(p, TT_JE_IDENT, at + k, TT_JE_PY_VALUE, at);
    }
    p->i += len;
    out->kind = kind;
    if (kind == TT_JSON_BOOL) out->b = word[0] == 't';
    if (kind == TT_JSON_FLOAT) out->f = word[0] == 'N' ? NAN : INFINITY;
    return true;
}

static bool tt_jp_number(tt_jp *p, tt_json *out) {
    int64_t start = p->i, j = start;
    bool real = false, py = p->doc->python;
    if (p->s[j] == '-') j++;
    if (j >= p->n) return tt_jp_err(p, TT_JE_EOF_VALUE, p->n, TT_JE_PY_VALUE, start);
    if (j > start && p->s[j] == 'I') {
        p->i = j;
        bool read = tt_jp_word(p, out, "Infinity", TT_JSON_FLOAT);
        if (read) out->f = -INFINITY;
        else if (py) p->doc->at = start;
        return read;
    }
    if (p->s[j] == '0') j++;
    else if (tt_json_digit(p->s, j, p->n)) j = tt_jp_digits(p, j);
    else return tt_jp_err(p, TT_JE_NUMBER, j, TT_JE_PY_VALUE, start);
    if (!py && p->s[j - 1] == '0' && tt_json_digit(p->s, j, p->n)) return tt_jp_fail(p, TT_JE_NUMBER, TT_JE_PY_VALUE, j);
    bool whole = !py || j >= p->n || !strchr(".eE", p->s[j]);
    if (whole && j - start - (p->s[start] == '-') > 4300) return tt_jp_fail(p, TT_JE_RANGE, TT_JE_BODY, start);
    int64_t digits_end = j;
    if (!tt_jp_fraction(p, &j, &real) || !tt_jp_exponent(p, &j, &real)) return false;
    p->i = j;
    if (!real) return tt_jp_integer(p, out, start, digits_end);
    out->kind = TT_JSON_FLOAT;
    out->f = tt_json_strtod(p->s + start, j - start);
    return true;
}

static bool tt_jp_value(tt_jp *p, tt_json *out);

static bool tt_jp_ended(tt_jp *p, int python_code) {
    return p->i >= p->n && !tt_jp_fail(p, TT_JE_EOF_VALUE, python_code, p->n);
}

static int64_t tt_json_key_hash(const tt_json *k) {
    tt_str s = tt_str_view(k->len ? k->ptr : "", k->len);
    return (int64_t)(tt_hash_str(&s) >> 1);
}

static bool tt_json_same_key(const tt_json *a, const tt_json *b) {
    if (a->kind != b->kind || a->len != b->len) return false;
    return a->len ? memcmp(a->ptr, b->ptr, (size_t)a->len) == 0 : a->i == b->i;
}

static int64_t tt_jp_find_key(tt_json *k, int64_t m, const tt_json *key, int64_t *slots, int64_t size, int64_t *at) {
    if (!slots) {
        for (int64_t j = 0; j < m; j++)
            if (tt_json_same_key(&k[j], key)) return j;
        return -1;
    }
    int64_t pos = tt_json_key_hash(key) & (size - 1);
    while (slots[pos] >= 0 && !tt_json_same_key(&k[slots[pos]], key)) pos = (pos + 1) & (size - 1);
    *at = pos;
    return slots[pos];
}

static int64_t tt_jp_dedupe(tt_jp *p, int64_t vbase, int64_t kbase) {
    int64_t n = p->ktop - kbase, m = 0, size = 0;
    if (n == 0) return 0;
    tt_json *k = p->keys + kbase, *v = p->vals + vbase;
    int64_t *slots = NULL;
    if (n > 16) {
        size = tt_grown(0, tt_size(0, n, 2), 32);
        slots = tt_alloc((size_t)tt_size(0, size, (int64_t)sizeof(int64_t)));
        for (int64_t i = 0; i < size; i++) slots[i] = -1;
    }
    for (int64_t i = 0, pos = 0; i < n; i++) {
        int64_t found = tt_jp_find_key(k, m, &k[i], slots, size, &pos);
        if (found >= 0) {
            v[found] = v[i];
            continue;
        }
        k[m] = k[i];
        v[m] = v[i];
        if (slots) slots[pos] = m;
        m++;
    }
    tt_free(slots);
    p->ktop = kbase + m;
    p->vtop = vbase + m;
    return m;
}

static bool tt_jp_trailing(tt_jp *p, int modern, int old, int64_t comma) {
    if (!p->doc->python) return tt_jp_fail(p, TT_JE_TRAILING_COMMA, 0, p->i);
    return TT_PYTHON >= 313 ? tt_jp_fail(p, 0, modern, comma) : tt_jp_fail(p, 0, old, p->i);
}

static void tt_jp_tree(tt_jp *p, const tt_json *node) {
    if (p->ttop == p->tcap) {
        p->tcap = tt_grown(p->tcap, p->ttop + 1, 64);
        p->trees = tt_realloc(p->trees, (size_t)tt_size(0, p->tcap, (int64_t)sizeof *p->trees));
    }
    if (node->held) p->trees[p->ttop++] = tt_any_whole(node);
    else p->trees[p->ttop++] = tt_any_of(node);
}

static bool tt_jp_close(tt_jp *p, char end, int eof, int bad, int64_t *comma) {
    tt_jp_space(p);
    if (p->i >= p->n) return tt_jp_fail(p, eof, TT_JE_PY_COMMA, p->n);
    if (p->s[p->i] == end) {
        p->i++;
        return true;
    }
    if (p->s[p->i] != ',') return tt_jp_fail(p, bad, TT_JE_PY_COMMA, p->i);
    *comma = p->i++;
    tt_jp_space(p);
    return false;
}

static bool tt_jp_items(tt_jp *p, tt_json *out) {
    int64_t base = p->vtop, first = p->ttop, comma = 0;
    p->i++;
    tt_jp_space(p);
    if (p->i >= p->n) return tt_jp_fail(p, TT_JE_EOF_LIST, TT_JE_PY_VALUE, p->n);
    if (p->s[p->i] == ']') p->i++;
    else for (;;) {
        tt_json item = {0};
        if (!tt_jp_value(p, &item)) return false;
        if (p->hold) tt_jp_tree(p, &item);
        else tt_jp_push(&p->vals, &p->vtop, &p->vcap, &item);
        if (tt_jp_close(p, ']', TT_JE_EOF_LIST, TT_JE_LIST_END, &comma)) break;
        if (p->doc->code || tt_jp_ended(p, TT_JE_PY_VALUE)) return false;
        if (p->s[p->i] == ']') return tt_jp_trailing(p, TT_JE_PY_TRAILING_LIST, TT_JE_PY_VALUE, comma);
    }
    if (p->hold) {
        tt_JsonTree made = tt_any_listed(TT_JSON_LIST, p->trees + first, p->ttop - first);
        *out = tt_any_seen(&made);
        p->ttop = first;
        return true;
    }
    int64_t n = p->vtop - base;
    out->kind = TT_JSON_LIST;
    out->len = n;
    out->items = tt_json_new(p->doc, (size_t)tt_size(0, n, (int64_t)sizeof(tt_json)));
    if (n) memcpy(out->items, p->vals + base, sizeof(tt_json) * (size_t)n);
    p->vtop = base;
    return true;
}

enum { TT_DEPTH_JITER = 200, TT_DEPTH_PYTHON = 1000, TT_DEPTH_HELD = 2000 };

static bool tt_jp_member(tt_jp *p) {
    bool other = p->limit == TT_DEPTH_HELD && p->i < p->n && p->s[p->i] == '@';
    if (!other && (p->i >= p->n || p->s[p->i] != '"'))
        return tt_jp_fail(p, p->i >= p->n ? TT_JE_EOF_OBJECT : TT_JE_KEY, TT_JE_PY_KEY, p->i);
    tt_json key = {0}, value = {0};
    p->i += other;
    if (!(other ? tt_jp_value(p, &key) : tt_jp_string(p, &key))) return false;
    if (p->hold) tt_jp_tree(p, &key);
    tt_jp_space(p);
    if (p->i >= p->n || p->s[p->i] != ':')
        return tt_jp_fail(p, p->i >= p->n ? TT_JE_EOF_OBJECT : TT_JE_COLON, TT_JE_PY_COLON, p->i);
    p->i++;
    if (!tt_jp_value(p, &value)) return false;
    if (p->hold) {
        tt_jp_tree(p, &value);
        return true;
    }
    tt_jp_push(&p->keys, &p->ktop, &p->kcap, &key);
    tt_jp_push(&p->vals, &p->vtop, &p->vcap, &value);
    return true;
}

static bool tt_jp_members(tt_jp *p, tt_json *out) {
    int64_t vbase = p->vtop, kbase = p->ktop, first = p->ttop, comma = 0;
    p->i++;
    tt_jp_space(p);
    if (p->i >= p->n) return tt_jp_fail(p, TT_JE_EOF_OBJECT, TT_JE_PY_KEY, p->n);
    if (p->s[p->i] == '}') p->i++;
    else for (;;) {
        if (!tt_jp_member(p)) return false;
        if (tt_jp_close(p, '}', TT_JE_EOF_OBJECT, TT_JE_OBJECT_END, &comma)) break;
        if (p->doc->code || tt_jp_ended(p, TT_JE_PY_KEY)) return false;
        if (p->s[p->i] == '}') return tt_jp_trailing(p, TT_JE_PY_TRAILING_OBJECT, TT_JE_PY_KEY, comma);
    }
    if (p->hold) {
        tt_JsonTree made = tt_any_keyed(p->trees + first, (p->ttop - first) / 2);
        *out = tt_any_seen(&made);
        p->ttop = first;
        return true;
    }
    int64_t m = tt_jp_dedupe(p, vbase, kbase);
    size_t bytes = (size_t)tt_size(0, m, (int64_t)sizeof(tt_json));
    out->kind = TT_JSON_OBJECT;
    out->len = m;
    out->items = tt_json_new(p->doc, bytes);
    out->names = tt_json_new(p->doc, bytes);
    if (m) memcpy(out->items, p->vals + vbase, bytes);
    if (m) memcpy(out->names, p->keys + kbase, bytes);
    p->vtop = vbase;
    p->ktop = kbase;
    return true;
}

static bool tt_jp_nested(tt_jp *p, tt_json *out, bool list) {
    if (++p->depth > p->limit) return tt_jp_fail(p, TT_JE_DEPTH, TT_JE_DEPTH, p->i);
    bool ok = list ? tt_jp_items(p, out) : tt_jp_members(p, out);
    p->depth--;
    return ok;
}

static bool tt_jp_kept(tt_jp *p, tt_json *out) {
    p->i++;
    bool ok = tt_jp_nested(p, out, true);
    out->kind = TT_JSON_KEPT;
    return ok;
}

static bool tt_jp_value(tt_jp *p, tt_json *out) {
    tt_jp_space(p);
    if (tt_jp_ended(p, TT_JE_PY_VALUE)) return false;
    char c = p->s[p->i];
    if (c == '{' || c == '[') return tt_jp_nested(p, out, c == '[');
    if (c == '"') return tt_jp_string(p, out);
    if (c == 't') return tt_jp_word(p, out, "true", TT_JSON_BOOL);
    if (c == 'f') return tt_jp_word(p, out, "false", TT_JSON_BOOL);
    if (c == 'n') return tt_jp_word(p, out, "null", TT_JSON_NULL);
    if (c == 'N') return tt_jp_word(p, out, "NaN", TT_JSON_FLOAT);
    if (c == 'I') return tt_jp_word(p, out, "Infinity", TT_JSON_FLOAT);
    if (c == '-' || tt_json_digit(p->s, p->i, p->n)) return tt_jp_number(p, out);
    if (c == '@' && p->limit == TT_DEPTH_HELD) return tt_jp_kept(p, out);
    return tt_jp_fail(p, TT_JE_VALUE, TT_JE_PY_VALUE, p->i);
}

static bool tt_json_utf8_valid(const char *s, int64_t n) {
    for (int64_t i = 0, k; i < n; i += k) {
        if (i + 8 <= n && (tt_swar_load(s + i) & tt_swar_fill(0x80)) == 0) {
            k = 8;
            continue;
        }
        k = tt_json_utf8_length((const unsigned char *)s + i, n - i);
        if (!k) return false;
    }
    return true;
}

static bool tt_json_parse_into(tt_str *text, tt_json_doc *doc, bool python, int limit, tt_JsonTree *into) {
    *doc = (tt_json_doc){0};
    doc->python = python;
    tt_jp p = {.hold = into != NULL};
    p.doc = doc;
    p.s = doc->text = text->ptr;
    p.n = doc->text_len = text->len;
    p.limit = limit;
    if (python && !into && p.n >= 3 && memcmp(p.s, "\xEF\xBB\xBF", 3) == 0) {
        p.s = doc->text = text->ptr + 3;
        p.n = doc->text_len = text->len - 3;
    }
    tt_json root = {0};
    bool ok = !python || tt_json_utf8_valid(p.s, p.n) || tt_jp_fail(&p, 0, TT_JE_BODY, 0);
    ok = ok && tt_jp_value(&p, &root);
    tt_jp_space(&p);
    ok = ok && (p.i >= p.n || tt_jp_fail(&p, TT_JE_TRAILING, TT_JE_PY_EXTRA, p.i));
    if (ok && !into) {
        doc->root = tt_json_new(doc, sizeof(tt_json));
        *doc->root = root;
    } else if (into) {
        if (root.kind || ok) tt_jp_tree(&p, &root);
        if (ok) *into = p.trees[--p.ttop];
        while (p.ttop) tt_drop_JsonTree(&p.trees[--p.ttop]);
        tt_free(p.trees);
    }
    if (into || !ok) tt_json_free(doc);
    tt_free(p.vals);
    tt_free(p.keys);
    return ok;
}

static bool tt_json_parse_as(tt_str *text, tt_json_doc *doc, bool python, int limit) {
    return tt_json_parse_into(text, doc, python, limit, NULL);
}

static bool tt_json_parse(tt_str *text, tt_json_doc *doc) {
    return tt_json_parse_as(text, doc, false, TT_DEPTH_JITER);
}

static bool tt_json_parse_python(tt_str *text, tt_json_doc *doc) {
    return tt_json_parse_as(text, doc, true, TT_DEPTH_PYTHON);
}

static bool tt_json_parse_held(tt_str *text, tt_json_doc *doc) {
    return tt_json_parse_as(text, doc, false, TT_DEPTH_HELD);
}

static void tt_json_spread(tt_json_doc *d, tt_json *to, const tt_JsonTree *v) {
    *to = tt_any_seen(v);
    if (tt_json_traits(to) & TT_KEPT_STANDS) {
        tt_json_spread(d, to, &to->block->items[TT_KEPT_JSON]);
        return;
    }
    if (!to->held) return;
    tt_any_block *b = to->block;
    bool object = to->kind == TT_JSON_OBJECT;
    int64_t width = object ? 2 : 1;
    size_t bytes = (size_t)tt_size(0, to->len, (int64_t)sizeof(tt_json));
    tt_json *items = tt_json_new(d, bytes), *names = object ? tt_json_new(d, bytes) : NULL;
    for (int64_t i = 0; i < to->len; i++) {
        if (object) names[i] = tt_any_seen(&b->items[2 * i]);
        tt_json_spread(d, &items[i], &b->items[width * i + width - 1]);
    }
    to->held = false;
    to->items = items;
    to->names = names;
}

static tt_json *tt_json_opened(tt_json *node, const char *name) {
    if (!tt_json_typed(node)) return node;
    bool same = tt_json_named_as(&node->items[TT_KEPT_CLASS], name, (int64_t)strlen(name));
    return same ? &node->items[TT_KEPT_JSON] : node;
}

static tt_json *tt_json_of_tree(const tt_JsonTree *v, tt_json_doc *d) {
    *d = (tt_json_doc){0};
    d->root = tt_json_new(d, sizeof(tt_json));
    tt_JsonTree *kept = tt_json_new(d, sizeof(tt_JsonTree));
    *kept = tt_copy_JsonTree(v);
    d->kept = kept;
    tt_json_spread(d, d->root, kept);
    return d->root;
}

static void tt_json_line_column(const tt_json_doc *d, int64_t *line, int64_t *column) {
    int64_t l = 1, last = 0;
    for (int64_t i = 0; i < d->text_len; i++) {
        if (d->text[i] == '\n') {
            l++;
            last = i + 1;
        }
        if (i == d->at) {
            *line = l;
            *column = i + 1 - last;
            return;
        }
    }
    *line = l;
    *column = d->text_len - last;
}

static void tt_json_python_place(const tt_json_doc *d, int64_t *line, int64_t *column) {
    int64_t at = d->at < d->text_len ? d->at : d->text_len, last = 0;
    *line = 1;
    for (int64_t i = 0; i < at; i++) {
        if (d->text[i] != '\n') continue;
        *line += 1;
        last = i + 1;
    }
    *column = tt_count_chars(d->text + last, at - last) + 1;
}

static int64_t tt_json_error_chars(const tt_json_doc *d) {
    int64_t at = d->at < d->text_len ? d->at : d->text_len;
    return tt_count_chars(d->text, at);
}

static void tt_json_describe(const tt_json_doc *d, tt_text *out) {
    const char *msg = tt_json_messages[d->code];
    tt_text_put(out, msg, strlen(msg));
    if (d->python) return;
    int64_t line, column;
    tt_json_line_column(d, &line, &column);
    char tail[64];
    int k = snprintf(tail, sizeof tail, " at line %lld column %lld", (long long)line, (long long)column);
    tt_text_put(out, tail, (size_t)k);
}
