enum { TT_IN_PATH, TT_IN_QUERY, TT_IN_HEADER, TT_IN_COOKIE, TT_IN_BODY, TT_IN_FIELD, TT_IN_FORM };
enum { TT_WEB_SPANS = 32, TT_WEB_MOUNTS = 4, TT_WEB_MOUNT_SPANS = 8 };

typedef struct tt_web_table tt_web_table;

typedef struct {
    const char *path;
    const char *const *methods;
    const char *page_type, *page;
    int64_t page_len, number;
    tt_web_table *mount;
    bool websocket;
    int64_t low;
} tt_web_route;

struct tt_web_table {
    const tt_web_route *routes;
    int64_t route_count;
    const char *host;
    int port;
    bool info, access;
    const char *root;
    int64_t app;
    tt_route *patterns;
};

typedef struct {
    const tt_route *route;
    int64_t skip;
    tt_span spans[TT_WEB_MOUNT_SPANS];
} tt_web_mount;

typedef struct tt_deflate tt_deflate;
struct tt_deflate {
    void (*feed)(tt_deflate *z, const char *p, int64_t n, bool last, tt_text *out);
    void (*drop)(tt_deflate *z);
    void (*empty)(tt_deflate *z, tt_response *r, tt_text *out);
    int64_t minimum;
    bool started, zipped;
};

typedef struct {
    tt_request *request;
    tt_response *response;
    tt_task *inner;
    tt_deflate *zip;
    bool ran, wanted, released, live, followed;
    tt_errors errors;
    tt_json_doc doc;
    tt_json raw;
    tt_json *body;
    tt_pairs query, cookies, decoded;
    tt_form form;
    const char *refused;
    bool query_read, cookies_read, direct, answered, touched, matched, too_large;
    int64_t found;
    const tt_route *route;
    const char *allow;
    const tt_web_table *scope;
    int64_t skip, depth;
    const char *lead;
    tt_web_mount mounts[TT_WEB_MOUNTS];
    tt_span spans[TT_WEB_SPANS];
} tt_web_ctx;

static void tt_ws_deny(tt_ws *ws);
static tt_web_table *tt_web_table_used;
static const char *tt_web_host;

static tt_web_ctx *tt_web_of(void *request) { return (tt_web_ctx *)(intptr_t)*(int64_t *)request; }

static void tt_web_ctx_drop(tt_web_ctx *c) {
    if (c->zip) c->zip->drop(c->zip);
    c->zip = NULL;
    tt_errors_drop(&c->errors);
    tt_json_free(&c->doc);
    tt_pairs_drop(&c->query);
    tt_pairs_drop(&c->cookies);
    tt_form_drop(&c->form);
    tt_pairs_drop(&c->decoded);
}

static void tt_web_compile(tt_web_table *table) {
    const int64_t n = table->route_count;
    size_t bytes = (size_t)tt_size(0, n + 1, (int64_t)sizeof(tt_route));
    table->patterns = tt_alloc(bytes);
    memset(table->patterns, 0, bytes);
    for (int64_t i = 0; i < n; i++) {
        tt_route_compile(table->routes[i].path, &table->patterns[i]);
        table->patterns[i].hidden = table->routes[i].websocket || table->routes[i].low > 0;
        if (table->routes[i].mount) tt_web_compile(table->routes[i].mount);
    }
}

static void tt_web_patterns_drop(tt_web_table *table) {
    for (int64_t i = table->route_count - 1; i >= 0; i--) {
        tt_route_drop(&table->patterns[i]);
        if (table->routes[i].mount) tt_web_patterns_drop(table->routes[i].mount);
    }
    tt_free(table->patterns);
}

static void tt_web_header(tt_web_ctx *c, const char *name, const char *value, int64_t n) {
    tt_response_header(c->response, name, tt_str_new(value, n));
}

static bool tt_web_bare(int status) { return status < 200 || status == 204 || status == 304; }

static void tt_web_header_text(tt_web_ctx *c, tt_str *name, tt_str *value) {
    tt_text key = {0};
    tt_http_lower(&key, name->ptr, name->len);
    tt_text_put(&key, "", 1);
    tt_bytes sent = tt_str_encode(value, TT_LATIN1_CODEC, TT_REPLACE_ERRORS, 0);
    tt_web_header(c, key.ptr, sent.ptr, sent.len);
    tt_drop_str(&sent);
    tt_free(key.ptr);
}

static void tt_json_restyle(tt_text *out, int line) {
    tt_str j = tt_text_take(out);
    int64_t indent = (tt_json_style & TT_STYLE_INDENT) ? 2 : -2;
    tt_str s = tt_web_dumps(&j, indent, false, (tt_json_style & TT_STYLE_SORT) != 0, line);
    tt_drop_str(&j);
    tt_text_put(out, s.ptr, (size_t)s.len);
    tt_drop_str(&s);
    if (tt_json_style & TT_STYLE_NEWLINE) tt_text_put(out, "\n", 1);
}

static void tt_web_reply(tt_web_ctx *c, int status, const char *type, tt_text *body) {
    char digits[24];
    bool bare = tt_web_bare(status);
    c->response->status = status;
    c->answered = true;
    c->live = false;
    tt_str length = tt_int_text(digits, (int64_t)body->len);
    if (!bare) tt_web_header(c, "content-length", length.ptr, length.len);
    if (type) tt_web_header(c, "content-type", type, (int64_t)strlen(type));
    tt_drop_str(&c->response->body);
    c->response->body = tt_text_take(body);
}

static bool tt_web_accepts(const tt_web_route *route, const tt_str *method) {
    for (const char *const *m = route->methods; *m; m++)
        if ((int64_t)strlen(*m) == method->len && memcmp(*m, method->ptr, (size_t)method->len) == 0) return true;
    return false;
}

static void tt_web_quote(tt_text *out, const char *p, int64_t n) {
    tt_url_quote(p, n, ":/%#?=@[]!$&'()*+,;", out);
}

static tt_str tt_web_quote_text(tt_str *url, int line) {
    (void)line;
    tt_text out = {0};
    tt_web_quote(&out, url->ptr, url->len);
    return tt_text_take(&out);
}

static void tt_web_moved(tt_web_ctx *c, int status, tt_str *url) {
    tt_text none = {0};
    tt_web_reply(c, status, NULL, &none);
    tt_response_header(c->response, "location", tt_web_quote_text(url, 0));
}

static tt_str tt_web_date(int64_t after, int line) {
    (void)line;
    char text[64];
    int n = tt_http_time(text, sizeof text, time(NULL) + (time_t)after);
    return tt_str_new(text, n);
}

static void tt_web_redirect(tt_web_ctx *c, const tt_text *path) {
    tt_text url = {0}, none = {0};
    tt_str host = tt_no_str();
    tt_json_puts(&url, "http://");
    if (tt_request_header(c->request, "host", &host)) {
        tt_web_quote(&url, host.ptr, host.len);
    } else {
        tt_json_puts(&url, tt_web_host);
        tt_json_puts(&url, ":");
        tt_json_put_int(&url, tt_http_bound_port);
    }
    tt_web_quote(&url, path->ptr, (int64_t)path->len);
    if (c->request->query.len > 0) {
        tt_json_puts(&url, "?");
        tt_web_quote(&url, c->request->query.ptr, c->request->query.len);
    }
    tt_web_reply(c, 307, NULL, &none);
    tt_response_header(c->response, "location", tt_text_take(&url));
}

static tt_str *tt_web_info;

static void tt_web_put_text(tt_text *page, char kind, char slot) {
    const tt_str *text = &tt_web_info[slot <= '9' ? slot - '0' : slot - 'a' + 10];
    if (kind == 3) tt_text_put(page, text->ptr, (size_t)text->len);
    else tt_json_put_str(page, text->ptr, text->len);
}

static tt_str tt_web_root_path(tt_web_ctx *c) {
    tt_text out = {0};
    if (c->lead) tt_json_puts(&out, c->lead);
    tt_text_put(&out, c->request->path.ptr, (size_t)c->skip);
    return tt_text_take(&out);
}

static void tt_web_put_page(tt_web_ctx *c, const tt_web_route *route, tt_text *page) {
    const char *p = route->page;
    int64_t from = 0;
    for (int64_t i = 0; i < route->page_len; i++) {
        if (p[i] < 1 || p[i] > 4) continue;
        tt_text_put(page, p + from, (size_t)(i - from));
        if (p[i] == 1 || p[i] == 2) {
            tt_str root = tt_web_root_path(c);
            if (p[i] == 1) tt_text_put(page, root.ptr, (size_t)root.len);
            else tt_json_put_str(page, root.ptr, root.len);
            tt_drop_str(&root);
        }
        else {
            char slot = p[i + 1];
            tt_web_put_text(page, p[i], slot);
            i++;
        }
        from = i + 1;
    }
    tt_text_put(page, p + from, (size_t)(route->page_len - from));
}

static int64_t tt_web_answers(tt_web_ctx *c, const tt_web_table *table, int64_t i) {
    const tt_web_route *route = table->routes + i;
    c->route = table->patterns + i;
    c->scope = table;
    if (!route->page) return route->number;
    tt_text page = {0};
    tt_web_put_page(c, route, &page);
    tt_web_reply(c, 200, route->page_type, &page);
    return 0;
}

static int64_t tt_web_scan(tt_web_ctx *c, const tt_web_table *table);

static int64_t tt_web_enter(tt_web_ctx *c, const tt_web_table *table, int64_t i, int64_t size) {
    tt_web_mount *mount = &c->mounts[c->depth++];
    mount->route = &table->patterns[i];
    mount->skip = c->skip;
    c->skip += size - 1 - mount->spans[mount->route->params - 1].len;
    return tt_web_scan(c, table->routes[i].mount);
}

static int64_t tt_web_scan(tt_web_ctx *c, const tt_web_table *table) {
    const char *path = c->request->path.ptr + c->skip;
    int64_t size = c->request->path.len - c->skip, partial = -1, low = -1;
    for (int64_t i = 0; i < table->route_count; i++) {
        const tt_web_route *route = &table->routes[i];
        tt_span *spans = route->mount ? c->mounts[c->depth].spans : c->spans;
        if (!route->mount && route->websocket != (c->request->ws != NULL)) continue;
        if (route->low > 0) {
            bool higher = low < 0 || route->low > table->routes[low].low;
            if (higher && tt_route_match(&table->patterns[i], path, size, spans)) low = i;
            continue;
        }
        if (!tt_route_match(&table->patterns[i], path, size, spans)) continue;
        if (route->mount) return tt_web_enter(c, table, i, size);
        if (route->websocket || tt_web_accepts(route, &c->request->method)) return tt_web_answers(c, table, i);
        if (partial < 0) partial = i;
    }
    c->scope = table;
    if (c->request->ws != NULL) {
        tt_ws_deny(c->request->ws);
        return 0;
    }
    if (partial >= 0) {
        c->route = &table->patterns[partial];
        return -1 - partial;
    }
    tt_text to = {0}, full = {0};
    bool found = tt_url_redirect_slashes(table->patterns, table->route_count, path, size, &to);
    if (found) {
        tt_text_put(&full, c->request->path.ptr, (size_t)c->skip);
        tt_text_put(&full, to.ptr, to.len);
        tt_web_redirect(c, &full);
    }
    tt_free(to.ptr);
    tt_free(full.ptr);
    if (!found && low >= 0) {
        tt_route_match(&table->patterns[low], path, size, c->spans);
        return tt_web_answers(c, table, low);
    }
    return found ? 0 : -1 - table->route_count;
}

static int64_t tt_web_match(void *request, int line) {
    (void)line;
    tt_web_ctx *c = tt_web_of(request);
    if (c->matched) return c->found;
    const tt_web_table *table = tt_web_table_used;
    const char *path = c->request->path.ptr;
    int64_t size = c->request->path.len, root = table->root ? (int64_t)strlen(table->root) : 0;
    c->skip = 0;
    c->depth = 0;
    c->lead = table->root;
    if (root > 0 && size >= root && memcmp(path, table->root, (size_t)root) == 0 && (size == root || path[root] == '/')) {
        c->skip = root;
        c->lead = NULL;
    }
    c->found = tt_web_scan(c, table);
    c->matched = true;
    return c->found;
}

static void tt_web_touch(void *session, int line) {
    (void)line;
    tt_web_of(session)->touched = true;
}

static bool tt_web_touched(void *request, int line) {
    (void)line;
    return tt_web_of(request)->touched;
}

static int64_t tt_web_scope(void *request, int line) {
    (void)line;
    return tt_web_of(request)->scope->app;
}

static tt_str tt_web_allowed(void *request, int64_t matched, int line) {
    (void)line;
    const tt_web_table *scope = tt_web_of(request)->scope;
    int64_t partial = -1 - matched;
    tt_text out = {0};
    if (partial == scope->route_count) return tt_no_str();
    const char *const *methods = scope->routes[partial].methods;
    for (int64_t i = 0; methods[i]; i++) {
        if (i) tt_json_puts(&out, ", ");
        tt_json_puts(&out, methods[i]);
    }
    return tt_text_take(&out);
}

static tt_str tt_web_phrase(int64_t status, int line) {
    (void)line;
    const char *phrase = tt_http_phrase((int)status);
    tt_text out = {0};
    tt_json_quote(&out, phrase);
    return tt_text_take(&out);
}

static bool tt_web_is_json(const tt_str *type) {
    int64_t n = 0, a = 0, slash = -1;
    while (n < type->len && type->ptr[n] != ';') n++;
    while (a < n && tt_v_space(type->ptr[a])) a++;
    while (n > a && tt_v_space(type->ptr[n - 1])) n--;
    for (int64_t i = a; i < n; i++) {
        if (type->ptr[i] != '/') continue;
        if (slash >= 0) return false;
        slash = i;
    }
    if (slash < 0 || !tt_http_ieq(type->ptr + a, slash - a, "application")) return false;
    const char *sub = type->ptr + slash + 1;
    int64_t m = n - slash - 1;
    return tt_http_ieq(sub, m, "json") || (m >= 5 && tt_http_ieq(sub + m - 5, 5, "+json"));
}

static bool tt_web_limits(void *request, int64_t body, int64_t fields, int64_t files, int64_t part, bool reads, int line) {
    (void)line;
    tt_web_ctx *c = tt_web_of(request);
    tt_str length = tt_no_str();
    c->form.custom = fields >= 0 || files >= 0 || part >= 0;
    c->form.cap[TT_CAP_FIELDS] = fields >= 0 ? fields : TT_FORM_LIMIT;
    c->form.cap[TT_CAP_FILES] = files >= 0 ? files : TT_FORM_LIMIT;
    c->form.cap[TT_CAP_PART] = part >= 0 ? part : TT_PART_LIMIT;
    if (body < 0) return true;
    int64_t declared = tt_request_header(c->request, "content-length", &length) ? tt_http_digits(length.ptr, length.len) : -1;
    if (declared <= body) {
        c->too_large = reads && c->request->body.len > body;
        return true;
    }
    tt_text out = {0};
    tt_json_puts(&out, "Content Too Large");
    tt_web_reply(c, 413, "text/plain; charset=utf-8", &out);
    return false;
}

static int64_t tt_web_refusal(void *request, int line) {
    (void)line;
    return tt_web_of(request)->too_large ? 413 : 400;
}

static bool tt_web_body(void *request, int64_t mode, int line) {
    (void)line;
    tt_web_ctx *c = tt_web_of(request);
    tt_str *text = &c->request->body, type = tt_no_str();
    c->refused = c->too_large ? "Content Too Large" : "There was an error parsing the body";
    if (c->too_large) return false;
    if (mode == 1) {
        const char *error = tt_request_header(c->request, "content-type", &type) ? tt_form_parse(&c->form, &type, text) : NULL;
        if (error) c->refused = error;
        return error == NULL;
    }
    if (text->len == 0) return true;
    bool typed = tt_request_header(c->request, "content-type", &type) && type.len > 0;
    if (typed ? !tt_web_is_json(&type) : mode != 2) {
        c->raw = tt_v_text_node(text);
        c->body = &c->raw;
        return true;
    }
    if (tt_json_parse_python(text, &c->doc)) {
        c->body = c->doc.root;
        return true;
    }
    if (c->doc.code == TT_JE_BODY) return false;
    tt_loc body = {NULL, "body", 0};
    tt_errors_json_invalid(&c->errors, &c->doc, &body);
    return true;
}

static tt_str tt_web_refused(void *request, int line) {
    (void)line;
    const char *why = tt_web_of(request)->refused;
    tt_text out = {0};
    tt_json_quote(&out, why);
    return tt_text_take(&out);
}

static int64_t tt_web_count(void *request, int line) {
    (void)line;
    return tt_web_of(request)->errors.count;
}

static tt_str tt_web_errors(void *request, int line) {
    (void)line;
    tt_errors *e = &tt_web_of(request)->errors;
    tt_text out = {0};
    tt_json_puts(&out, "[");
    tt_text_put(&out, e->data.ptr, e->data.len);
    tt_json_puts(&out, "]");
    return tt_text_take(&out);
}

static tt_str tt_web_body_json(void *request, int line) {
    (void)line;
    tt_web_ctx *c = tt_web_of(request);
    tt_text out = {0};
    tt_str *text = &c->request->body;
    if (c->body) tt_json_put_node(&out, c->body, true);
    else if (text->len > 0 && c->errors.count > 0) tt_json_put_str(&out, text->ptr, text->len);
    else tt_json_puts(&out, "null");
    return tt_text_take(&out);
}

static void tt_web_invalid(void *request, int line) {
    (void)line;
    tt_web_ctx *c = tt_web_of(request);
    tt_text out = {0};
    tt_errors_json(&c->errors, &out);
    tt_web_reply(c, 422, "application/json", &out);
}

static bool tt_web_same(const tt_str *name, const char *key) {
    return name->len == (int64_t)strlen(key) && memcmp(name->ptr, key, (size_t)name->len) == 0;
}

static int64_t tt_web_matching(tt_pairs *pairs, const char *key, tt_json *found, bool many) {
    int64_t n = 0;
    for (int64_t i = 0; i < pairs->len; i++) {
        if (!tt_web_same(&pairs->items[i].name, key)) continue;
        if (found) found[many ? n : 0] = tt_v_text_node(&pairs->items[i].value);
        n++;
    }
    return n;
}

static tt_json tt_web_header_node(tt_web_ctx *c, tt_str *value) {
    bool plain = true;
    for (int64_t i = 0; i < value->len; i++) plain = plain && (unsigned char)value->ptr[i] < 0x80;
    if (plain) return tt_v_text_node(value);
    tt_str text = tt_latin1_str(value->ptr, value->len);
    *tt_pairs_add(&c->decoded) = (tt_pair){tt_no_str(), text};
    return tt_v_text_node(&text);
}

static bool tt_web_same_name(const char *a, int64_t an, const char *b, int64_t bn) {
    if (an != bn) return false;
    for (int64_t i = 0; i < an; i++)
        if (tolower((unsigned char)a[i]) != tolower((unsigned char)b[i])) return false;
    return true;
}

static int64_t tt_web_headers(tt_web_ctx *c, const char *key, tt_json *found, bool many) {
    int64_t n = 0;
    for (int64_t i = 0; i < c->request->header_count; i++) {
        tt_header *h = &c->request->headers[i];
        if (!tt_web_same_name(h->name.ptr, h->name.len, key, (int64_t)strlen(key))) continue;
        if (found && (many || n == 0)) found[n] = tt_web_header_node(c, &h->value);
        n++;
    }
    return n;
}

static int64_t tt_web_segment(tt_web_ctx *c, const char *key, tt_json *found) {
    for (int64_t i = 0; i < c->route->count; i++) {
        const tt_seg *seg = &c->route->segs[i];
        if (!seg->param || seg->name_len != (int64_t)strlen(key) || memcmp(seg->name, key, (size_t)seg->name_len) != 0) continue;
        tt_span span = c->spans[seg->index];
        tt_str text = tt_str_view(c->request->path.ptr + c->skip + span.at, span.len);
        if (found) *found = tt_v_text_node(&text);
        return 1;
    }
    return 0;
}

static bool tt_web_blank(const tt_form_item *it) {
    return it->is_file ? it->filename.len == 0 && it->data.len == 0 : it->text.len == 0;
}

static int64_t tt_web_next(tt_web_ctx *c, const char *key, int64_t from) {
    while (from < c->form.count && !tt_web_same(&c->form.items[from].name, key)) from++;
    return from;
}

#define TT_WEB_NAMED(c, key, i) \
    for (int64_t i = tt_web_next(c, key, 0); i < (c)->form.count; i = tt_web_next(c, key, i + 1))

static int64_t tt_web_forms(tt_web_ctx *c, const char *key, tt_json *found, bool many) {
    int64_t n = 0;
    TT_WEB_NAMED(c, key, i) {
        tt_form_item *it = &c->form.items[i];
        if (it->is_file) continue;
        if (found) found[many ? n : 0] = tt_v_text_node(&it->text);
        n = many || it->text.len > 0 ? n + 1 : 0;
    }
    return n;
}

static int64_t tt_web_files(tt_web_ctx *c, const char *key, tt_form_item **found) {
    int64_t n = 0;
    TT_WEB_NAMED(c, key, i) {
        tt_form_item *it = &c->form.items[i];
        if (it->is_file && tt_web_blank(it)) continue;
        if (found) found[n] = it;
        n++;
    }
    return n;
}

static bool tt_web_file(tt_web_ctx *c, const char *key, tt_form_item **found) {
    int64_t last = -1;
    TT_WEB_NAMED(c, key, i) last = i;
    if (last < 0 || tt_web_blank(&c->form.items[last])) return false;
    if (found) *found = &c->form.items[last];
    return true;
}

static tt_bytes tt_web_file_bytes(const tt_form_item *it) {
    const tt_str *held = it->is_file ? &it->data : &it->text;
    return tt_bytes_new(held->ptr, held->len);
}

static bool tt_web_not_file(tt_errors *e, const tt_loc *loc, tt_str *text) {
    const char *msg = "Value error, Expected UploadFile, received: <class 'str'>";
    tt_json input = tt_v_text_node(text);
    tt_errors_add(e, "value_error", loc, tt_str_view(msg, (int64_t)strlen(msg)), &input, tt_ascii_view("{\"error\":{}}", 12));
    return false;
}

typedef struct {
    const char *key;
    bool many;
    const char *field;
} tt_web_name;

static bool tt_web_named(const tt_web_name *names, int64_t n, const tt_json *key, bool fold) {
    for (int64_t i = 0; i < n; i++) {
        tt_str text = tt_str_view(key->ptr, key->len);
        bool wire = fold ? tt_web_same_name(key->ptr, key->len, names[i].key, (int64_t)strlen(names[i].key))
                         : tt_web_same(&text, names[i].key);
        if (wire || tt_web_same(&text, names[i].field)) return true;
    }
    return false;
}

static tt_json tt_web_lower_name(tt_web_ctx *c, tt_str *name) {
    tt_str lower = tt_str_new(name->ptr, name->len);
    for (int64_t i = 0; i < lower.len; i++) lower.ptr[i] = (char)tolower((unsigned char)lower.ptr[i]);
    *tt_pairs_add(&c->decoded) = (tt_pair){tt_no_str(), lower};
    return tt_v_text_node(&lower);
}

static void tt_web_relabel(tt_errors *e, size_t from, const char *group, const char *was, const char *now) {
    char needle[256];
    int n = snprintf(needle, sizeof needle, "\"loc\":[\"%s\",\"%s\"", group, was);
    if (n <= 0 || n >= (int)sizeof needle) return;
    size_t len = (size_t)n, name = strlen(was);
    for (size_t i = from; i + len <= e->data.len; i++)
        if (memcmp(e->data.ptr + i, needle, len) == 0) memcpy(e->data.ptr + i + len - 1 - name, now, name);
}

static int64_t tt_web_texts(tt_web_ctx *c, int in, const char *key, tt_json *found, bool many);

static tt_pairs *tt_web_in(tt_web_ctx *c, int in) { return in == TT_IN_QUERY ? &c->query : &c->cookies; }

static tt_json tt_web_extra_name(tt_web_ctx *c, int in, int64_t i) {
    if (in == TT_IN_HEADER) return tt_web_lower_name(c, &c->request->headers[i].name);
    tt_pairs *pairs = tt_web_in(c, in);
    return tt_v_text_node(in == TT_IN_FORM ? &c->form.items[i].name : &pairs->items[i].name);
}

static tt_json tt_web_extra_value(tt_web_ctx *c, int in, int64_t i) {
    if (in == TT_IN_HEADER) return tt_web_header_node(c, &c->request->headers[i].value);
    tt_pairs *pairs = tt_web_in(c, in);
    return tt_v_text_node(in == TT_IN_FORM ? &c->form.items[i].text : &pairs->items[i].value);
}

static int64_t tt_web_grouped(tt_web_ctx *c, int in, tt_json *found, int64_t from, int64_t to) {
    int64_t kept = from;
    for (int64_t i = from; i < to; i++) {
        tt_json *name = &found->names[i], *value = &found->items[i];
        int64_t same = 1, last = i;
        bool seen = false;
        for (int64_t j = from; j < kept; j++) seen = seen || tt_json_same_text(name, &found->names[j]);
        if (seen) continue;
        for (int64_t j = i + 1; j < to; j++)
            if (tt_json_same_text(name, &found->names[j])) same++, last = j;
        tt_json one = found->items[in == TT_IN_COOKIE ? last : i];
        if (same > 1 && in != TT_IN_COOKIE) {
            one = (tt_json){.kind = TT_JSON_LIST, .len = same};
            one.items = tt_json_new(&c->doc, (size_t)tt_size(0, same, (int64_t)sizeof(tt_json)));
            one.items[0] = *value;
            for (int64_t j = i + 1, k = 1; j < to; j++)
                if (tt_json_same_text(name, &found->names[j])) one.items[k++] = found->items[j];
        }
        found->names[kept] = *name;
        found->items[kept++] = one;
    }
    return kept;
}

static bool tt_web_object(tt_web_ctx *c, int in, const tt_web_name *names, int64_t count, tt_json *found) {
    tt_pairs *pairs = tt_web_in(c, in);
    tt_web_texts(c, in, "", NULL, false);
    int64_t more = in == TT_IN_FORM ? c->form.count : in == TT_IN_HEADER ? c->request->header_count : pairs->len, n = 0;
    size_t size = (size_t)tt_size(0, count + more + 1, (int64_t)sizeof(tt_json));
    *found = (tt_json){.kind = TT_JSON_OBJECT};
    found->names = tt_json_new(&c->doc, size);
    found->items = tt_json_new(&c->doc, size);
    for (int64_t i = 0; i < count; i++) {
        int64_t k = tt_web_texts(c, in, names[i].key, NULL, names[i].many);
        if (k == 0) continue;
        tt_json *value = &found->items[n];
        if (names[i].many) {
            *value = (tt_json){.kind = TT_JSON_LIST, .len = k};
            value->items = tt_json_new(&c->doc, (size_t)tt_size(0, k, (int64_t)sizeof(tt_json)));
        }
        tt_web_texts(c, in, names[i].key, names[i].many ? value->items : value, names[i].many);
        found->names[n++] = (tt_json){.kind = TT_JSON_STR, .ptr = names[i].field, .len = (int64_t)strlen(names[i].field)};
    }
    int64_t first = n;
    for (int64_t i = 0; i < more; i++) {
        tt_json key = tt_web_extra_name(c, in, i);
        bool file = in == TT_IN_FORM && c->form.items[i].is_file;
        if (file || tt_web_named(names, count, &key, in == TT_IN_HEADER)) continue;
        found->items[n] = tt_web_extra_value(c, in, i);
        found->names[n++] = key;
    }
    n = tt_web_grouped(c, in, found, first, n);
    found->len = n;
    return true;
}

static int64_t tt_web_texts(tt_web_ctx *c, int in, const char *key, tt_json *found, bool many) {
    if (in == TT_IN_PATH) return tt_web_segment(c, key, found);
    if (in == TT_IN_HEADER) return tt_web_headers(c, key, found, many);
    if (in == TT_IN_FORM) return tt_web_forms(c, key, found, many);
    if (in == TT_IN_QUERY) {
        if (!c->query_read) tt_query_parse(c->request->query.ptr, c->request->query.len, &c->query);
        c->query_read = true;
        return tt_web_matching(&c->query, key, found, many);
    }
    for (int64_t i = 0; !c->cookies_read && i < c->request->header_count; i++) {
        tt_header *h = &c->request->headers[i];
        if (tt_http_ieq(h->name.ptr, h->name.len, "cookie")) tt_cookies_parse(h->value.ptr, h->value.len, &c->cookies);
    }
    c->cookies_read = true;
    return tt_web_matching(&c->cookies, key, found, many);
}

static bool tt_web_field(tt_web_ctx *c, const char *key, tt_json *found) {
    if (!c->body || c->body == &c->raw) return false;
    if (c->body->kind != TT_JSON_OBJECT) return found == NULL;
    tt_json *value = tt_json_get(c->body, key, (int64_t)strlen(key));
    if (value && found) *found = *value;
    return value != NULL;
}

static bool tt_web_find(tt_web_ctx *c, int in, const char *key, bool many, tt_json *found) {
    if (in == TT_IN_BODY) {
        if (c->body && found) *found = *c->body;
        return c->body != NULL;
    }
    if (in == TT_IN_FIELD) return tt_web_field(c, key, found);
    if (!found || !many) return tt_web_texts(c, in, key, found, many) > 0;
    int64_t n = tt_web_texts(c, in, key, NULL, many);
    if (n == 0) return false;
    *found = (tt_json){.kind = TT_JSON_LIST, .len = n};
    found->items = tt_alloc((size_t)tt_size(0, n, (int64_t)sizeof(tt_json)));
    tt_web_texts(c, in, key, found->items, many);
    return true;
}

static tt_str tt_web_part(void *request, int64_t part, int line) {
    (void)line;
    tt_web_ctx *c = tt_web_of(request);
    tt_request *r = c->request;
    if (part == 3) {
        tt_json host = {0};
        if (tt_web_headers(c, "host", &host, false) > 0) return tt_str_new(host.ptr, host.len);
        tt_text local = {0};
        tt_json_puts(&local, tt_web_host);
        tt_json_puts(&local, ":");
        tt_json_put_int(&local, tt_http_bound_port);
        return tt_text_take(&local);
    }
    if (part == 5) return tt_latin1_str(r->body.ptr, r->body.len);
    if (part == 6) return tt_web_root_path(c);
    return tt_copy_str(part == 0 ? &r->method : part == 1 ? &r->path : part == 2 ? &r->query : &r->client_host);
}

static int64_t tt_web_port(void *request, int line) {
    (void)line;
    return tt_web_of(request)->request->client_port;
}

static int64_t tt_web_mounted(const tt_web_ctx *c) {
    int64_t n = 0;
    for (int64_t m = 0; m < c->depth; m++) n += c->mounts[m].route->params - 1;
    return n;
}

static int64_t tt_web_pairs_of(tt_web_ctx *c, int64_t kind, tt_pairs **pairs) {
    if (kind == 0) return c->request->header_count;
    if (kind == 4) return c->response->header_count;
    if (kind == 3) return tt_web_mounted(c) + (c->route ? c->route->params : 0);
    tt_web_texts(c, kind == 1 ? TT_IN_QUERY : TT_IN_COOKIE, "", NULL, false);
    *pairs = kind == 1 ? &c->query : &c->cookies;
    return (*pairs)->len;
}

static int64_t tt_web_pairs(void *request, int64_t kind, int line) {
    (void)line;
    tt_pairs *pairs = NULL;
    return tt_web_pairs_of(tt_web_of(request), kind, &pairs);
}

static tt_str tt_web_parameter(tt_web_ctx *c, int64_t i, bool value) {
    const tt_route *route = c->route;
    const tt_span *spans = c->spans;
    int64_t skip = c->skip;
    for (int64_t m = 0; m < c->depth; m++) {
        int64_t held = c->mounts[m].route->params - 1;
        if (i >= held) {
            i -= held;
            continue;
        }
        route = c->mounts[m].route;
        spans = c->mounts[m].spans;
        skip = c->mounts[m].skip;
        break;
    }
    const tt_seg *seg = route->segs;
    while (!seg->param || seg->index != i) seg++;
    if (!value) return tt_str_new(seg->name, seg->name_len);
    return tt_str_new(c->request->path.ptr + skip + spans[i].at, spans[i].len);
}

static tt_str tt_web_pair(void *request, int64_t kind, int64_t i, bool value, int line) {
    (void)line;
    tt_web_ctx *c = tt_web_of(request);
    tt_pairs *pairs = NULL;
    if (kind == 3) return tt_web_parameter(c, i, value);
    tt_web_pairs_of(c, kind, &pairs);
    if (kind == 0 || kind == 4) {
        tt_header *h = kind == 0 ? &c->request->headers[i] : &c->response->headers[i];
        tt_json text = tt_web_header_node(c, value ? &h->value : &h->name);
        return tt_str_new(text.ptr, text.len);
    }
    return tt_copy_str(value ? &pairs->items[i].value : &pairs->items[i].name);
}

static int64_t tt_web_reply_status(void *request, int line) {
    (void)line;
    return tt_web_of(request)->response->status;
}

static tt_bytes tt_web_reply_body(void *request, int line) {
    (void)line;
    tt_str *body = &tt_web_of(request)->response->body;
    return body->len == 0 ? tt_bytes_new("", 0) : tt_bytes_new(body->ptr, body->len);
}

static void tt_web_reply_clear(void *request, int line) {
    (void)line;
    tt_web_ctx *c = tt_web_of(request);
    tt_http_headers_drop(c->response->headers, c->response->header_count);
    tt_drop_str(&c->response->body);
    *c->response = (tt_response){.body = tt_no_str()};
    c->answered = c->direct = false;
}

static void tt_web_http_response(void *request, int64_t status, tt_str *detail, tt_str *headers, int line) {
    (void)line;
    tt_web_ctx *c = tt_web_of(request);
    tt_json_doc doc = {0};
    tt_json_parse(headers, &doc);
    bool bare = tt_web_bare((int)status) || status == 205;
    tt_text out = {0};
    if (!bare) {
        tt_json_puts(&out, "{\"detail\":");
        tt_text_put(&out, detail->ptr, (size_t)detail->len);
        tt_json_puts(&out, "}");
    }
    for (int64_t i = 0; doc.root->kind == TT_JSON_OBJECT && i < doc.root->len; i++) {
        tt_str name = tt_str_view(doc.root->names[i].ptr, doc.root->names[i].len);
        tt_str value = tt_str_view(doc.root->items[i].ptr, doc.root->items[i].len);
        tt_web_header_text(c, &name, &value);
    }
    tt_web_reply(c, (int)status, bare ? NULL : "application/json", &out);
    tt_json_free(&doc);
}

static void tt_web_server_error(void *request, tt_str *text, int line) {
    (void)line;
    tt_text out = {0};
    tt_http_report(text);
    tt_json_puts(&out, "Internal Server Error");
    tt_web_reply(tt_web_of(request), 500, "text/plain; charset=utf-8", &out);
}

static void tt_web_empty(void *request, int status, const char *type) {
    tt_text out = {0};
    tt_web_ctx *c = tt_web_of(request);
    bool bare = tt_web_bare(status);
    if (!bare) tt_json_puts(&out, "null");
    tt_web_reply(c, status, type, &out);
}

static bool tt_web_answered(void *request, int line) {
    (void)line;
    return tt_web_of(request)->answered;
}

static void tt_web_started(int line) {
    (void)line;
    tt_http_ready = true;
}

static int tt_web_usage(const char *program, const char *message) {
    fprintf(stderr, "Usage: %s [OPTIONS]\nTry '%s --help' for help.\n\nError: %s\n", program, program, message);
    return 2;
}

static int tt_web_help(const char *program, const tt_web_table *table) {
    printf("Usage: %s [OPTIONS]\n\nOptions:\n", program);
    printf("  --host TEXT       Bind socket to this host.  [default: %s]\n", table->host);
    printf("  --port INTEGER    Bind socket to this port.  [default: %d]\n", table->port);
    printf("  --access-log      Enable access log.\n  --no-access-log   Disable access log.\n");
    printf("  --help            Show this message and exit.\n");
    return 0;
}

static bool tt_web_flag(const char *arg, const char *name) {
    size_t n = strlen(name);
    return strncmp(arg, name, n) == 0 && (arg[n] == 0 || arg[n] == '=');
}

static int tt_web_option(int argc, char **argv, int *at, tt_web_table *table) {
    const char *arg = argv[*at];
    bool host = tt_web_flag(arg, "--host"), port = tt_web_flag(arg, "--port");
    char message[300];
    if (strcmp(arg, "--no-access-log") == 0 || strcmp(arg, "--access-log") == 0) {
        table->access = strcmp(arg, "--access-log") == 0;
        return -1;
    }
    if (strcmp(arg, "--help") == 0) return tt_web_help(argv[0], table);
    if (!host && !port) {
        snprintf(message, sizeof message, arg[0] == '-' ? "No such option: %.200s" : "Got unexpected extra argument (%.200s)", arg);
        return tt_web_usage(argv[0], message);
    }
    const char *eq = strchr(arg, '='), *value = eq ? eq + 1 : *at + 1 < argc ? argv[++*at] : NULL;
    if (!value) {
        snprintf(message, sizeof message, "Option '%.6s' requires an argument.", arg);
        return tt_web_usage(argv[0], message);
    }
    if (host) {
        table->host = value;
        return -1;
    }
    char *end;
    long number = strtol(value, &end, 10);
    if (*value == 0 || *end != 0 || number < 0 || number > 65535) {
        snprintf(message, sizeof message, "Invalid value for '--port': '%.100s' is not a valid integer.", value);
        return tt_web_usage(argv[0], message);
    }
    table->port = (int)number;
    return -1;
}

static int tt_web_options(int argc, char **argv, tt_web_table *table) {
    int status = -1;
    for (int i = 1; i < argc && status < 0; i++) status = tt_web_option(argc, argv, &i, table);
    return status;
}

static int tt_web_run(tt_web_table *table, tt_app app) {
    tt_web_table_used = table;
    tt_web_compile(table);
    tt_web_host = table->host;
    tt_http_access_log = table->access && table->info;
    tt_http_log_on = table->info;
    int status = tt_http_serve(table->host, table->port, app);
    tt_web_patterns_drop(table);
    return status;
}
