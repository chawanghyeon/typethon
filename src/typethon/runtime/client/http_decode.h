#include <strings.h>
#include <zlib.h>

typedef struct {
    char *ptr;
    int64_t len, cap;
} tt_net_buf;

typedef struct {
    const char *ptr;
    int64_t len;
} tt_net_text;

typedef struct {
    int mode, state;
    int64_t left;
} tt_net_frame;

enum { TT_NB_FULL = -2, TT_NB_FIXED = 0, TT_NB_CHUNKED, TT_NB_CLOSE };
enum { TT_NC_SIZE, TT_NC_DATA, TT_NC_CRLF, TT_NC_TAIL, TT_NC_END };
enum { TT_ND_ONE, TT_ND_MEMBERS, TT_ND_WHOLE };

static bool tt_net_fits(tt_net_buf *b, int64_t more) {
    int64_t need = tt_size(b->len, more, 1);
    if (need <= b->cap) return true;
    int64_t cap = tt_grown(b->cap, need, 512);
    char *grown = realloc(b->ptr, (size_t)cap);
    if (grown == NULL) return false;
    if (b->ptr == NULL) TT_COUNT(1);
    b->ptr = grown;
    b->cap = cap;
    return true;
}

static void tt_net_reserve(tt_net_buf *b, int64_t more) {
    if (!tt_net_fits(b, more)) tt_out_of_memory();
}

static void tt_net_put(tt_net_buf *b, const char *p, int64_t n) {
    if (n <= 0) return;
    tt_net_reserve(b, n);
    memcpy(b->ptr + b->len, p, (size_t)n);
    b->len += n;
}

static void tt_net_put_text(tt_net_buf *b, const char *s) { tt_net_put(b, s, (int64_t)strlen(s)); }

static void tt_net_quote(tt_net_buf *out, const char *p, int64_t n, const char *quoted) {
    static const char upper[] = "0123456789ABCDEF";
    for (int64_t i = 0; i < n; i++) {
        unsigned char c = (unsigned char)p[i];
        if (c > 0x20 && c < 0x7f && strchr(quoted, c) == NULL) {
            tt_net_put(out, p + i, 1);
        } else {
            char e[3] = {'%', upper[c >> 4], upper[c & 15]};
            tt_net_put(out, e, 3);
        }
    }
}

static void tt_net_clear(tt_net_buf *b) {
    tt_free(b->ptr);
    *b = (tt_net_buf){NULL, 0, 0};
}

static char *tt_net_dup(const char *p, int64_t n) {
    char *s = tt_alloc((size_t)tt_size(1, n, 1));
    if (n > 0) memcpy(s, p, (size_t)n);
    s[n] = 0;
    return s;
}

static char *tt_net_dup_text(const char *s) { return tt_net_dup(s, (int64_t)strlen(s)); }

static char *tt_net_take_text(tt_net_buf *b) {
    char *s = tt_net_dup(b->ptr, b->len);
    tt_net_clear(b);
    return s;
}

static size_t tt_net_line_size(const char *line, const char *end) { return end ? (size_t)(end - line) : strlen(line); }

static tt_net_text tt_net_trim(const char *p, int64_t n) {
    while (n > 0 && tt_isspace((unsigned char)p[0])) p++, n--;
    while (n > 0 && tt_isspace((unsigned char)p[n - 1])) n--;
    return (tt_net_text){p, n};
}

static bool tt_net_named(tt_net_text word, const char *name) {
    return word.len == (int64_t)strlen(name) && strncasecmp(word.ptr, name, (size_t)word.len) == 0;
}

static bool tt_net_find_header(const char *blob, const char *name, const char **value, int64_t *len) {
    size_t n = strlen(name);
    const char *line = blob;
    while (*line) {
        const char *end = strchr(line, '\n');
        size_t size = tt_net_line_size(line, end);
        if (size > n && line[n] == ':' && strncasecmp(line, name, n) == 0) {
            const char *v = line + n + 1;
            while (v < line + size && *v == ' ') v++;
            *value = v;
            *len = (int64_t)(line + size - v);
            return true;
        }
        if (!end) break;
        line = end + 1;
    }
    return false;
}

static bool tt_net_has_word(const char *v, int64_t len, const char *word) {
    int64_t n = (int64_t)strlen(word);
    for (int64_t i = 0; i + n <= len; i++) {
        if (strncasecmp(v + i, word, (size_t)n) == 0) return true;
    }
    return false;
}

static bool tt_net_header_has(const char *blob, const char *name, const char *word) {
    const char *v = NULL;
    int64_t n = 0;
    return tt_net_find_header(blob, name, &v, &n) && tt_net_has_word(v, n, word);
}

static void tt_net_inflate_text(z_stream *z, int rc, char *why, size_t room) {
    const char *known = rc == Z_MEM_ERROR ? "out of memory" : "incomplete or truncated stream";
    const char *detail = z->msg ? z->msg : known;
    snprintf(why, room, "Error %d while decompressing data: %s", rc, detail);
}

static uInt tt_net_span(int64_t n) { return n < INT32_MAX ? (uInt)n : (uInt)INT32_MAX; }

static int tt_net_inflate_step(z_stream *z, int64_t *left, tt_net_buf *out) {
    if (z->avail_in == 0) {
        z->avail_in = tt_net_span(*left);
        *left -= (int64_t)z->avail_in;
    }
    if (!tt_net_fits(out, 4096)) return Z_MEM_ERROR;
    uInt room = tt_net_span(out->cap - out->len);
    z->next_out = (Bytef *)(out->ptr + out->len);
    z->avail_out = room;
    int rc = inflate(z, Z_NO_FLUSH);
    out->len += (int64_t)(room - z->avail_out);
    return rc;
}

static int tt_net_inflate(const tt_net_buf *in, int window, bool members, tt_net_buf *out, char *why, size_t room) {
    z_stream z;
    memset(&z, 0, sizeof z);
    int64_t left = in->len;
    int rc = inflateInit2(&z, window);
    z.next_in = (Bytef *)in->ptr;
    bool later = false;
    while (rc == Z_OK) {
        rc = tt_net_inflate_step(&z, &left, out);
        if (!members || rc != Z_STREAM_END || left + (int64_t)z.avail_in == 0) continue;
        later = true;
        rc = inflateReset(&z);
    }
    bool ended = rc == Z_STREAM_END || (rc == Z_BUF_ERROR && left + (int64_t)z.avail_in == 0);
    if (later && rc == Z_DATA_ERROR) ended = true;
    if (!ended) tt_net_inflate_text(&z, rc, why, room);
    inflateEnd(&z);
    return ended ? Z_OK : rc;
}

static int64_t tt_net_past_zeros(z_stream *z, int64_t *left) {
    int64_t rest = *left + (int64_t)z->avail_in;
    while (rest > 0 && z->next_in[0] == 0) {
        z->next_in++;
        rest--;
    }
    z->avail_in = tt_net_span(rest);
    *left = rest - (int64_t)z->avail_in;
    return rest;
}

static int tt_net_inflate_whole(const tt_net_buf *in, int window, tt_net_buf *made, char *why, size_t room) {
    z_stream z;
    memset(&z, 0, sizeof z);
    bool gzip = window == 31;
    int64_t left = in->len;
    int rc = inflateInit2(&z, window);
    z.next_in = (Bytef *)in->ptr;
    while (rc == Z_OK) {
        rc = tt_net_inflate_step(&z, &left, made);
        if (gzip && rc == Z_STREAM_END && tt_net_past_zeros(&z, &left) > 0) rc = inflateReset(&z);
    }
    int64_t rest = left + (int64_t)z.avail_in;
    bool cut = rc == Z_BUF_ERROR && rest == 0;
    const char *said = cut && gzip ? "Gzip data is incomplete" : NULL;
    if (rc == Z_STREAM_END && rest > 0) said = "Trailing data after end of deflate stream.";
    if (said != NULL) snprintf(why, room, "%s", said);
    else if (!cut && rc != Z_STREAM_END) tt_net_inflate_text(&z, rc, why, room);
    inflateEnd(&z);
    if (said != NULL) return Z_STREAM_ERROR;
    return cut || rc == Z_STREAM_END ? Z_OK : rc;
}

static int tt_net_inflate_by(int rule, const tt_net_buf *in, int window, tt_net_buf *out, char *why, size_t room) {
    if (rule == TT_ND_WHOLE) return tt_net_inflate_whole(in, window, out, why, room);
    return tt_net_inflate(in, window, rule == TT_ND_MEMBERS && window == 31, out, why, room);
}

static bool tt_net_zipped(tt_net_text word, bool members) {
    return tt_net_named(word, "gzip") || (members && tt_net_named(word, "x-gzip"));
}

static int tt_net_decode_one(const char *name, int64_t n, int rule, tt_net_buf *body, char *why, size_t room) {
    tt_net_text word = tt_net_trim(name, n);
    bool gzip = tt_net_zipped(word, rule == TT_ND_MEMBERS);
    bool deflate = tt_net_named(word, "deflate");
    if (!gzip && !deflate) return Z_OK;
    tt_net_buf out = {NULL, 0, 0};
    int rc = tt_net_inflate_by(rule, body, gzip ? 31 : 15, &out, why, room);
    if (rc != Z_OK && rc != Z_MEM_ERROR && rc != Z_STREAM_ERROR && deflate) {
        out.len = 0;
        rc = tt_net_inflate_by(rule, body, -15, &out, why, room);
    }
    if (rc == Z_OK) {
        tt_net_clear(body);
        *body = out;
    } else {
        tt_net_clear(&out);
    }
    return rc;
}

static int tt_net_decode(const char *list, int64_t n, int rule, tt_net_buf *body, char *why, size_t room) {
    int64_t end = n;
    int rc = Z_OK;
    while (end > 0 && rc == Z_OK && body->len > 0) {
        int64_t start = end;
        while (start > 0 && list[start - 1] != ',') start--;
        rc = tt_net_decode_one(list + start, end - start, rule, body, why, room);
        end = start > 0 ? start - 1 : 0;
    }
    return rc;
}

static int64_t tt_net_eol(const tt_net_buf *in, int64_t pos) {
    for (int64_t i = pos; i + 1 < in->len; i++) {
        if (in->ptr[i] == '\r' && in->ptr[i + 1] == '\n') return i;
    }
    return -1;
}

static int tt_net_chunk_size(tt_net_frame *f, tt_net_buf *in, int64_t *pos) {
    int64_t eol = tt_net_eol(in, *pos);
    if (eol < 0) return in->len - *pos > 1024 ? -1 : 0;
    int64_t size = 0, i = *pos;
    for (; i < eol && tt_isxdigit((unsigned char)in->ptr[i]); i++) {
        int digit = in->ptr[i] > '9' ? (in->ptr[i] | 32) - 'a' + 10 : in->ptr[i] - '0';
        if (size > ((int64_t)1 << 56)) return -1;
        size = size * 16 + digit;
    }
    if (i == *pos || (i < eol && in->ptr[i] != ';' && in->ptr[i] != ' ')) return -1;
    *pos = eol + 2;
    f->left = size;
    f->state = size == 0 ? TT_NC_TAIL : TT_NC_DATA;
    return 1;
}

static int tt_net_chunk_end(tt_net_frame *f, tt_net_buf *in, int64_t *pos) {
    if (f->state == TT_NC_CRLF) {
        if (in->len - *pos < 2) return 0;
        if (in->ptr[*pos] != '\r' || in->ptr[*pos + 1] != '\n') return -1;
        *pos += 2;
        f->state = TT_NC_SIZE;
        return 1;
    }
    int64_t eol = tt_net_eol(in, *pos);
    if (eol < 0) return in->len - *pos > 8192 ? -1 : 0;
    if (eol == *pos) f->state = TT_NC_END;
    *pos = eol + 2;
    return 1;
}

static int tt_net_unframe(tt_net_frame *f, tt_net_buf *in, int64_t *pos, tt_net_buf *out) {
    for (;;) {
        int64_t room = in->len - *pos;
        if (f->mode == TT_NB_CLOSE || f->mode == TT_NB_FIXED || f->state == TT_NC_DATA) {
            int64_t n = f->mode == TT_NB_CLOSE || room < f->left ? room : f->left;
            if (!tt_net_fits(out, n)) return TT_NB_FULL;
            tt_net_put(out, in->ptr + *pos, n);
            *pos += n;
            if (f->mode == TT_NB_CLOSE) return 0;
            f->left -= n;
            if (f->left > 0) return 0;
            if (f->mode == TT_NB_FIXED) return 1;
            f->state = TT_NC_CRLF;
            continue;
        }
        int step = f->state == TT_NC_SIZE ? tt_net_chunk_size(f, in, pos) : tt_net_chunk_end(f, in, pos);
        if (step <= 0) return step;
        if (f->state == TT_NC_END) return 1;
    }
}

static void tt_net_compact(tt_net_buf *in, int64_t *pos) {
    if (*pos <= 0) return;
    memmove(in->ptr, in->ptr + *pos, (size_t)(in->len - *pos));
    in->len -= *pos;
    *pos = 0;
}

typedef struct {
    int status, minor;
    char *reason;
    tt_net_buf headers;
} tt_net_head;

static bool tt_net_status_line(const char *p, int64_t n, tt_net_head *h) {
    if (n < 12 || strncmp(p, "HTTP/1.", 7) != 0 || (p[7] != '0' && p[7] != '1') || p[8] != ' ') return false;
    if (!tt_isdigit((unsigned char)p[9]) || !tt_isdigit((unsigned char)p[10]) || !tt_isdigit((unsigned char)p[11])) return false;
    h->minor = p[7] - '0';
    h->status = (p[9] - '0') * 100 + (p[10] - '0') * 10 + (p[11] - '0');
    int64_t skip = n > 12 && p[12] == ' ' ? 13 : 12;
    h->reason = tt_net_dup(p + skip, n > skip ? n - skip : 0);
    return true;
}

static bool tt_net_header_line(const char *p, int64_t n, tt_net_buf *out) {
    const char *colon = memchr(p, ':', (size_t)n);
    if (colon == NULL || colon == p || *p == ' ' || *p == '\t') return false;
    const char *v = colon + 1;
    const char *end = p + n;
    while (v < end && (*v == ' ' || *v == '\t')) v++;
    while (end > v && (end[-1] == ' ' || end[-1] == '\t')) end--;
    tt_net_put(out, p, colon - p);
    tt_net_put(out, ": ", 2);
    tt_net_put(out, v, end - v);
    tt_net_put(out, "\n", 1);
    return true;
}

static int64_t tt_net_line_len(const char *line, const char *eol) {
    return eol - line - (eol > line && eol[-1] == '\r');
}

static bool tt_net_blank(const char *line, const char *end) {
    return line >= end || *line == '\n' || (*line == '\r' && line + 1 < end && line[1] == '\n');
}

static bool tt_net_line_add(tt_net_buf *whole, const char *p, int64_t n, bool spaced) {
    if (memchr(p, 0, (size_t)n) != NULL || memchr(p, '\r', (size_t)n) != NULL) return false;
    int64_t from = 0;
    if (whole->len > 0) {
        while (spaced && from < n && (p[from] == ' ' || p[from] == '\t')) from++;
        tt_net_put(whole, spaced ? " " : "\r", 1);
    }
    tt_net_put(whole, p + from, n - from);
    return true;
}

static bool tt_net_parse_head(const char *p, int64_t n, tt_net_head *h, bool spaced) {
    const char *end = p + n;
    const char *eol = memchr(p, '\n', (size_t)n);
    bool read = eol != NULL && tt_net_status_line(p, tt_net_line_len(p, eol), h);
    while (read && !tt_net_blank(eol + 1, end)) {
        tt_net_buf whole = {NULL, 0, 0};
        do {
            const char *line = eol + 1;
            eol = memchr(line, '\n', (size_t)(end - line));
            read = eol != NULL && tt_net_line_add(&whole, line, tt_net_line_len(line, eol), spaced);
        } while (read && eol + 1 < end && (eol[1] == ' ' || eol[1] == '\t'));
        read = read && tt_net_header_line(whole.ptr, whole.len, &h->headers);
        tt_net_clear(&whole);
    }
    return read;
}
