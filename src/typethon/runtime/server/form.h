#include <strings.h>

#define TT_FORM_LIMIT 1000
#define TT_PART_LIMIT (1024 * 1024)

typedef struct {
    tt_str name, value;
} tt_form_header;

typedef struct {
    tt_str name, filename, content_type, text, data;
    bool is_file, has_type;
    tt_form_header *headers;
    int64_t header_count;
} tt_form_item;

enum { TT_CAP_FIELDS, TT_CAP_FILES, TT_CAP_PART };

typedef struct {
    tt_form_item *items;
    int64_t count, fields, files, cap[3];
    bool custom;
    char message[96];
} tt_form;

static int64_t tt_form_cap(const tt_form *f, int which) {
    if (f->custom) return f->cap[which];
    return which == TT_CAP_PART ? TT_PART_LIMIT : TT_FORM_LIMIT;
}

static const char *tt_form_too_many(tt_form *f, bool files) {
    int64_t most = tt_form_cap(f, files ? TT_CAP_FILES : TT_CAP_FIELDS);
    if (files) snprintf(f->message, sizeof f->message, "Too many files. Maximum number of files is %lld.", (long long)most);
    else snprintf(f->message, sizeof f->message, "Too many fields. Maximum number of fields is %lld.", (long long)most);
    return f->message;
}

static const char *tt_form_too_big(tt_form *f, const char *what) {
    snprintf(f->message, sizeof f->message, "%s exceeded maximum size of %lldKB.", what, (long long)(tt_form_cap(f, TT_CAP_PART) / 1024));
    return f->message;
}


static tt_str tt_safe_decode(const char *p, int64_t n, int mode) {
    bool ascii = true;
    for (int64_t i = 0; i < n; i++) ascii = ascii && (unsigned char)p[i] < 0x80;
    int64_t codec = ascii || (mode == 0 && tt_json_utf8_valid(p, n)) ? TT_UTF8_CODEC : TT_LATIN1_CODEC;
    return tt_decoded(p, n, codec, TT_STRICT_ERRORS);
}

static void tt_form_flush(tt_text *out, tt_text *pending) {
    if (pending->len == 0) return;
    tt_str text = tt_decoded(pending->ptr, (int64_t)pending->len, TT_UTF8_CODEC, TT_REPLACE_ERRORS);
    tt_text_put(out, text.ptr, (size_t)text.len);
    tt_drop_str(&text);
    pending->len = 0;
}

static tt_str tt_unquote_plus(const char *p, int64_t n) {
    tt_text out = {0}, pending = {0};
    for (int64_t i = 0; i < n; i++) {
        int high = i + 2 < n && p[i] == '%' ? tt_hex_digit((unsigned char)p[i + 1]) : -1;
        int low = high >= 0 ? tt_hex_digit((unsigned char)p[i + 2]) : -1;
        if (low >= 0) {
            char byte = (char)((high << 4) | low);
            tt_text_put(&pending, &byte, 1);
            i += 2;
            continue;
        }
        tt_form_flush(&out, &pending);
        tt_str one = p[i] == '+' ? tt_str_new(" ", 1) : tt_latin1_str(p + i, 1);
        tt_text_put(&out, one.ptr, (size_t)one.len);
        tt_drop_str(&one);
    }
    tt_form_flush(&out, &pending);  
    tt_free(pending.ptr);
    return tt_text_take(&out);
}

static void tt_put_unescaped(tt_text *out, const char *p, size_t n, char escaped, char plain) {
    for (size_t i = 0; i < n; i++) {
        bool pair = p[i] == '\\' && i + 1 < n && p[i + 1] == escaped;
        char c = pair ? plain : p[i];
        tt_text_put(out, &c, 1);
        i += pair;
    }
}

static void tt_without_folder(tt_text *name) {
    bool drive = name->len >= 3 && name->ptr[1] == ':' && name->ptr[2] == '\\';
    bool share = name->len >= 2 && name->ptr[0] == '\\' && name->ptr[1] == '\\';
    if (!drive && !share) return;
    size_t from = name->len;
    while (name->ptr[from - 1] != '\\') from--;
    name->len -= from;
    memmove(name->ptr, name->ptr + from, name->len);
}

static bool tt_option(const char *header, int64_t n, const char *key, tt_text *value) {
    int64_t i = 0;
    size_t klen = strlen(key);
    bool found = false;
    while (i < n && header[i] != ';') i++;
    while (i < n) {
        int64_t at = i + 1, end = at;
        bool quoted = false;
        while (end < n && (quoted || header[end] != ';')) {
            if (quoted && header[end] == '\\') end++;
            else if (header[end] == '"') quoted = !quoted;
            end++;
        }
        end = end < n ? end : n;
        i = end;
        while (at < end && tt_isspace((unsigned char)header[at])) at++;
        int64_t eq = at;
        while (eq < end && header[eq] != '=') eq++;
        int64_t kend = eq;
        while (kend > at && tt_isspace((unsigned char)header[kend - 1])) kend--;
        if (eq == end || (size_t)(kend - at) != klen || strncasecmp(header + at, key, klen) != 0) continue;
        int64_t from = eq + 1, to = end;
        while (from < to && tt_isspace((unsigned char)header[from])) from++;
        while (to > from && tt_isspace((unsigned char)header[to - 1])) to--;
        bool quotes = to - from >= 2 && header[from] == '"' && header[to - 1] == '"';
        value->len = 0;
        found = true;
        if (quotes) {
            tt_text once = {0};
            tt_put_unescaped(&once, header + from + 1, (size_t)(to - from - 2), '\\', '\\');
            tt_put_unescaped(value, once.ptr, once.len, '"', '"');
            tt_free(once.ptr);
        } else tt_text_put(value, header + from, (size_t)(to - from));
    }
    if (found && strcmp(key, "filename") == 0) tt_without_folder(value);
    return found;
}

static int64_t tt_find_bytes(const char *p, int64_t n, int64_t from, const char *needle, int64_t m) {
    for (int64_t i = from; i + m <= n; i++)
        if (p[i] == needle[0] && memcmp(p + i, needle, (size_t)m) == 0) return i;
    return -1;
}

static tt_form_item tt_item_new(void) {
    tt_form_item it = {0};
    it.name = it.filename = it.content_type = it.text = it.data = tt_no_str();
    return it;
}

static void tt_item_drop(tt_form_item *it) {
    tt_drop_str(&it->name);
    tt_drop_str(&it->filename);
    tt_drop_str(&it->content_type);
    tt_drop_str(&it->text);
    tt_drop_bytes(&it->data);
    for (int64_t i = 0; i < it->header_count; i++) {
        tt_drop_str(&it->headers[i].name);
        tt_drop_str(&it->headers[i].value);
    }
    tt_free(it->headers);
}

static void tt_item_header(tt_form_item *it, const char *name, int64_t nlen, const char *value, int64_t vlen) {
    tt_text lower = {0};
    for (int64_t i = 0; i < nlen; i++) {
        char c = (char)tt_tolower((unsigned char)name[i]);
        tt_text_put(&lower, &c, 1);
    }
    it->headers = tt_realloc(it->headers, (size_t)tt_size(0, it->header_count + 1, (int64_t)sizeof(tt_form_header)));
    tt_form_header *h = &it->headers[it->header_count++];
    h->name = tt_text_str(&lower);
    h->value = tt_safe_decode(value, vlen, 2);
}

static void tt_form_push(tt_form *f, tt_form_item *it) {
    f->items = tt_realloc(f->items, (size_t)tt_size(0, f->count + 1, (int64_t)sizeof(tt_form_item)));
    f->items[f->count++] = *it;
}

static const char *tt_invalid_multipart = "Invalid multipart data.";

static bool tt_token_char(char c) { return tt_isalnum((unsigned char)c) || (c != 0 && strchr("!#$%&'*+.^_`|~-", c) != NULL); }

static const char *tt_incomplete = "";

enum { TT_PART_HEADERS = 8, TT_PART_HEADER = 4224, TT_BOUNDARY = 256 };
enum { TT_DELIM_CUT, TT_DELIM_BAD, TT_DELIM_NONE, TT_DELIM_PART, TT_DELIM_END };

typedef struct {
    tt_form *form;
    const char *p;
    int64_t n, at;
    tt_text delim;
    int mode, kind;
} tt_form_read;

static int tt_delim_kind(tt_form_read *r, int64_t at) {
    int64_t k = at, left = r->n - at;
    if (left >= 2 && r->p[at] == '-' && r->p[at + 1] == '-') return TT_DELIM_END;
    if (left == 1 && r->p[at] == '-') return TT_DELIM_CUT;
    while (k < r->n && (r->p[k] == ' ' || r->p[k] == '\t')) k++;
    if (k == r->n || (k + 1 == r->n && r->p[k] == '\r')) return TT_DELIM_CUT;
    if (r->p[k] != '\r' || r->p[k + 1] != '\n') return k > at ? TT_DELIM_BAD : TT_DELIM_NONE;
    r->at = k + 2;
    return TT_DELIM_PART;
}

static int tt_form_first(tt_form_read *r) {
    int64_t k = 0, mark = (int64_t)r->delim.len;
    while (k < r->n && (r->p[k] == '\r' || r->p[k] == '\n')) k++;
    if (k == r->n) return TT_DELIM_CUT;
    if (r->p[k] == '-') {
        int64_t same = r->n - k < mark - 2 ? r->n - k : mark - 2;
        if (memcmp(r->p + k, r->delim.ptr + 2, (size_t)same) != 0) return TT_DELIM_BAD;
        int kind = same < mark - 2 ? TT_DELIM_CUT : tt_delim_kind(r, k + same);
        return kind == TT_DELIM_NONE ? TT_DELIM_BAD : kind;
    }
    while ((k = tt_find_bytes(r->p, r->n, k, r->delim.ptr, mark)) >= 0) {
        k += mark;
        int kind = tt_delim_kind(r, k);
        if (kind == TT_DELIM_PART || kind == TT_DELIM_END) return kind;
    }
    return TT_DELIM_BAD;
}

static int64_t tt_form_data(tt_form_read *r) {
    int64_t mark = (int64_t)r->delim.len, end = r->at;
    bool here = r->n - end >= mark - 2 && memcmp(r->p + end, r->delim.ptr + 2, (size_t)(mark - 2)) == 0;
    for (;;) {
        if (!here) end = tt_find_bytes(r->p, r->n, end, r->delim.ptr, mark);
        r->kind = end < 0 ? TT_DELIM_CUT : tt_delim_kind(r, here ? end + mark - 2 : end + mark);
        if (r->kind != TT_DELIM_NONE) return end < 0 ? r->n : end;
        end += here ? 0 : mark;
        here = false;
    }
}

static const char *tt_part_field(tt_form_read *r, tt_form_item *it, tt_str *disposition) {
    const char *p = r->p + r->at;
    int64_t n = r->n - r->at, colon = 0, start = 0, end = 0;
    if (it->header_count == TT_PART_HEADERS) return tt_invalid_multipart;
    while (colon < n && p[colon] != ':' && tt_token_char(p[colon])) colon++;
    if (colon == n) return n > TT_PART_HEADER ? tt_invalid_multipart : tt_incomplete;
    if (colon == 0 || p[colon] != ':') return tt_invalid_multipart;
    for (start = colon + 1; start < n && p[start] == ' ';) start++;
    for (end = start; end < n && p[end] != '\r' && p[end] != '\n';) end++;
    if (end > TT_PART_HEADER || (end < n && p[end] == '\n')) return tt_invalid_multipart;
    if (end + 1 >= n) return tt_incomplete;
    if (p[end + 1] != '\n') return tt_invalid_multipart;
    tt_item_header(it, p, colon, p + start, end - start);
    r->at += end + 2;
    if (colon != 19 || strncasecmp(p, "content-disposition", 19) != 0) return NULL;
    bool again = disposition->len >= 0;
    *disposition = (tt_str){(char *)(uintptr_t)p + start, end - start, 0};
    return again ? "Duplicate \"Content-Disposition\" header." : NULL;
}

static const char *tt_part_headers(tt_form_read *r, tt_form_item *it, tt_str *disposition) {
    const char *error = NULL;
    while (!error && r->at < r->n && r->p[r->at] != '\r') error = tt_part_field(r, it, disposition);
    if (error) return error;
    if (r->at + 1 >= r->n) return tt_incomplete;
    if (r->p[r->at + 1] != '\n') return tt_invalid_multipart;
    r->at += 2;
    return NULL;
}

static const char *tt_part_identity(tt_form_item *it, tt_str *disposition, int mode) {
    tt_text name = {0}, filename = {0};
    if (disposition->len < 0 || !tt_option(disposition->ptr, disposition->len, "name", &name)) {
        tt_free(name.ptr);
        return "The Content-Disposition header field \"name\" must be provided.";
    }
    it->name = tt_safe_decode(name.ptr, (int64_t)name.len, mode);
    it->is_file = tt_option(disposition->ptr, disposition->len, "filename", &filename);
    if (it->is_file) it->filename = tt_safe_decode(filename.ptr, (int64_t)filename.len, mode);
    tt_free(name.ptr);
    tt_free(filename.ptr);
    for (int64_t k = 0; k < it->header_count; k++) {
        if (it->headers[k].name.len != 12 || memcmp(it->headers[k].name.ptr, "content-type", 12) != 0) continue;
        tt_drop_str(&it->content_type);
        it->content_type = tt_copy_str(&it->headers[k].value);
        it->has_type = true;
    }
    return NULL;
}

static const char *tt_part_count(tt_form *f, tt_form_item *it) {
    int64_t *counter = it->is_file ? &f->files : &f->fields;
    if (++*counter <= tt_form_cap(f, it->is_file ? TT_CAP_FILES : TT_CAP_FIELDS)) return NULL;
    return tt_form_too_many(f, it->is_file);
}

static const char *tt_part(tt_form_read *r) {
    tt_form *f = r->form;
    tt_form_item it = tt_item_new();
    tt_str disposition = {.len = -1};
    const char *error = tt_part_headers(r, &it, &disposition);
    if (!error) error = tt_part_identity(&it, &disposition, r->mode);
    if (!error) error = tt_part_count(f, &it);
    if (!error) {
        const char *data = r->p + r->at;
        int64_t size = tt_form_data(r) - (data - r->p);
        if (!it.is_file && size > tt_form_cap(f, TT_CAP_PART)) error = tt_form_too_big(f, "Part");
        else if (r->kind == TT_DELIM_BAD) error = tt_invalid_multipart;
        else if (r->kind == TT_DELIM_CUT) error = tt_incomplete;
        else if (it.is_file) it.data = tt_bytes_new(data, size);
        else it.text = tt_safe_decode(data, size, r->mode);
    }
    if (error) tt_item_drop(&it);
    else tt_form_push(f, &it);
    return error;
}

static const char *tt_multipart(tt_form *f, tt_str *body, tt_str *boundary, int mode) {
    if (boundary->len > TT_BOUNDARY) return tt_invalid_multipart;
    tt_form_read r = {.form = f, .p = body->ptr, .n = body->len, .mode = mode};
    const char *error = NULL;
    tt_text_put(&r.delim, "\r\n--", 4);
    tt_text_put(&r.delim, boundary->ptr, (size_t)boundary->len);
    r.kind = tt_form_first(&r);
    while (!error && r.kind == TT_DELIM_PART) error = tt_part(&r);
    if (!error && r.kind == TT_DELIM_BAD) error = tt_invalid_multipart;
    tt_free(r.delim.ptr);
    return error == tt_incomplete ? NULL : error;
}

static const char *tt_urlencoded(tt_form *f, tt_str *body) {
    const char *p = body->ptr;
    for (int64_t at = 0, end; at < body->len; at = end + 1) {
        end = at;
        while (end < body->len && p[end] != '&') end++;
        if (end == at) continue;
        int64_t eq = at;
        while (eq < end && p[eq] != '=') eq++;
        int64_t vstart = eq < end ? eq + 1 : end;
        if ((eq - at) + (end - vstart) > tt_form_cap(f, TT_CAP_PART)) return tt_form_too_big(f, "Field");
        if (++f->fields > tt_form_cap(f, TT_CAP_FIELDS)) return tt_form_too_many(f, false);
        tt_form_item it = tt_item_new();
        it.name = tt_unquote_plus(p + at, eq - at);
        it.text = tt_unquote_plus(p + vstart, end - vstart);
        tt_form_push(f, &it);
    }
    return NULL;
}

static bool tt_media_is(tt_str *header, const char *media) {
    int64_t end = 0, start = 0;
    while (end < header->len && header->ptr[end] != ';') end++;
    while (start < end && tt_isspace((unsigned char)header->ptr[start])) start++;
    while (end > start && tt_isspace((unsigned char)header->ptr[end - 1])) end--;
    return (size_t)(end - start) == strlen(media) && strncasecmp(header->ptr + start, media, (size_t)(end - start)) == 0;
}

static const char *tt_form_parse(tt_form *f, tt_str *content_type, tt_str *body) {
    if (tt_media_is(content_type, "application/x-www-form-urlencoded")) return tt_urlencoded(f, body);
    if (!tt_media_is(content_type, "multipart/form-data")) return NULL;
    tt_text boundary = {0}, charset = {0};
    const char *error = "Missing boundary in multipart.";
    if (tt_option(content_type->ptr, content_type->len, "boundary", &boundary) && boundary.len > 0) {
        bool named = tt_option(content_type->ptr, content_type->len, "charset", &charset);
        tt_str label = tt_str_view(charset.ptr, (int64_t)charset.len), boundary_str = tt_str_view(boundary.ptr, (int64_t)boundary.len);
        bool utf8 = !named || tt_media_is(&label, "utf-8") || tt_media_is(&label, "utf8");
        int mode = utf8 ? 0 : tt_media_is(&label, "ascii") || tt_media_is(&label, "us-ascii") ? 1 : 2;
        error = tt_multipart(f, body, &boundary_str, mode);
    }
    tt_free(boundary.ptr);
    tt_free(charset.ptr);
    return error;
}

static void tt_form_drop(tt_form *f) {
    for (int64_t i = 0; i < f->count; i++) tt_item_drop(&f->items[i]);
    tt_free(f->items);
    *f = (tt_form){0};
}
