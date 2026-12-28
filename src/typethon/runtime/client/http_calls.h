static void tt_net_free_all(void);
static int64_t tt_net_opened;

static tt_net_client *tt_net_held(int64_t handle) {
    for (tt_net_client *c = tt_net_clients; c != NULL; c = c->next) {
        if (c->number == handle) return c;
    }
    return NULL;
}

static bool tt_net_closed(int64_t handle, int line) {
    (void)line;
    tt_net_client *c = tt_net_held(handle);
    return c == NULL || c->closed;
}

static void tt_net_flush(tt_net_client *c) {
    while (c->idle != NULL) {
        tt_net_conn *old = c->idle;
        c->idle = old->next;
        tt_net_conn_close(old);
    }
}

static void tt_net_login_end(void *login, void (*drop)(void *)) {
    if (login == NULL) return;
    drop(login);
    tt_free(login);
}

static void tt_net_login_clear(tt_net_client *c) {
    void *was = c->login;
    c->login = NULL;
    c->lent = false;
    tt_net_login_end(was, c->drop_login);
}

static void tt_net_forget(int64_t client, int line) {
    (void)line;
    tt_net_client *c = tt_net_held(client);
    if (c != NULL) tt_net_login_clear(c);
}

static void tt_net_rest(int64_t client, int line) {
    (void)line;
    tt_net_client *c = tt_net_held(client);
    if (c != NULL) tt_net_flush(c);
}

static void tt_net_client_drop(tt_net_client *c) {
    tt_net_client **link = &tt_net_clients;
    while (*link != c) link = &(*link)->next;
    *link = c->next;
    tt_net_flush(c);
    tt_net_cookies_free(c->cookies);
    tt_net_way_drop(c->way);
    tt_net_login_clear(c);
    for (int i = 0; i < TT_NET_NOTES; i++) tt_drop_str(&c->notes[i]);
    tt_free(c);
}

static void tt_net_unpin(tt_net_client *c) {
    if (--c->refs == 0 && c->closed) tt_net_client_drop(c);
}

static int64_t tt_net_open_client(bool verify, int style, tt_str *cookies, int line) {
    (void)line;
    tt_net_client *c = tt_alloc(sizeof(tt_net_client));
    int64_t number = ++tt_net_opened;
    tt_net_way *way = tt_alloc(sizeof(tt_net_way));
    *way = (tt_net_way){.refs = 1, .verify = verify};
    bool newer = style == TT_NS_HTTPX2;
    *c = (tt_net_client){.way = way, .style = newer ? TT_NS_HTTPX : style, .newer = newer, .next = tt_net_clients, .number = number};
    for (int i = 0; i < TT_NET_NOTES; i++) c->notes[i] = tt_no_str();
    tt_net_cookies_add(&c->cookies, cookies);
    tt_net_clients = c;
    tt_on_exit(tt_net_free_all);
    return c->number;
}

static void tt_net_close_client(int64_t handle, int line) {
    (void)line;
    tt_net_client *c = tt_net_held(handle);
    if (c == NULL) return;
    c->closed = true;
    tt_net_flush(c);
    if (c->refs == 0) tt_net_client_drop(c);
}

static void tt_net_free_req(tt_net_req *r) {
    if (r->conn != NULL) tt_net_conn_close(r->conn);
    if (r->fd >= 0) close(r->fd);
    if (r->addrs != NULL) freeaddrinfo(r->addrs);
    tt_net_url_clear(&r->url);
    tt_free(r->method);
    tt_free(r->headers);
    tt_net_cookies_free(r->jar);
    tt_free(r->login);
    tt_free(r->answer);
    tt_free(r->error_text);
    tt_free(r->extra);
    tt_net_clear(&r->body);
    tt_net_clear(&r->kept);
    tt_net_clear(&r->out);
    tt_net_clear(&r->in);
    tt_net_clear(&r->raw);
    tt_net_head_clear(&r->head);
    tt_net_client *c = r->client;
    if (r->way != NULL) tt_net_way_drop(r->way);
    tt_free(r);
    if (c != NULL) tt_net_unpin(c);
}

static void tt_net_free_all(void) {
    while (tt_net_reqs != NULL) {
        tt_net_req *r = tt_net_reqs;
        tt_net_reqs = r->next;
        tt_net_free_req(r);
    }
    while (tt_net_clients != NULL) tt_net_client_drop(tt_net_clients);
}

static void tt_net_release(int64_t handle, int line) {
    (void)line;
    tt_net_req **link = &tt_net_reqs;
    while (*link != NULL && (int64_t)(intptr_t)*link != handle) link = &(*link)->next;
    tt_net_req *r = *link;
    if (r == NULL) return;
    *link = r->next;
    tt_net_free_req(r);
}

static tt_str tt_net_latin(const tt_str *text) {
    char *made = tt_net_dup(text->ptr, text->len);
    int64_t n = 0;
    for (int64_t i = 0; i < text->len; i++) {
        unsigned char c = (unsigned char)text->ptr[i];
        bool pair = (c == 0xC2 || c == 0xC3) && i + 1 < text->len;
        made[n++] = pair ? (char)((c & 3) << 6 | (text->ptr[++i] & 0x3F)) : (char)c;
    }
    made[n] = '\0';
    return (tt_str){.ptr = made, .len = n};
}

static int64_t tt_net_start(int64_t client, tt_str *method, tt_str *url, tt_str *headers, tt_str *cookies,
                            tt_bytes *body, double timeout, bool follow, int64_t max_redirects, int line) {
    (void)line;
    tt_net_req *r = tt_alloc(sizeof(tt_net_req));
    memset(r, 0, sizeof *r);
    r->fd = -1;
    r->method = tt_net_dup(method->ptr, method->len);
    r->headers = tt_net_latin(headers).ptr;
    tt_net_put(&r->body, body->ptr, body->len);
    r->timeout = r->patience = timeout;
    r->follow = follow;
    r->max_redirects = max_redirects;
    r->next = tt_net_reqs;
    tt_net_reqs = r;
    tt_net_client *c = tt_net_held(client);
    if (c == NULL || c->closed) {
        tt_net_fail(r, TT_NE_CLOSED, "Cannot send a request, as the client has been closed.");
        return (int64_t)(intptr_t)r;
    }
    r->client = c;
    c->refs++;
    r->way = c->way;
    r->way->refs++;
    r->jar = tt_net_cookies_copy(c->cookies);
    tt_str given = tt_net_latin(cookies);
    tt_net_cookies_add(&r->jar, &given);
    tt_free(given.ptr);
    char why[200];
    char *text = tt_net_dup(url->ptr, url->len);
    int kind = tt_net_url_parse(text, url->len, &r->url, why, sizeof why, c->style);
    tt_free(text);
    if (kind != TT_NE_NONE) tt_net_fail(r, kind, why);
    else r->login = tt_net_userinfo(&r->url, c->style);
    return (int64_t)(intptr_t)r;
}

static double tt_net_patient(const tt_net_req *r) { return r->phase < TT_NP_SEND ? r->patience : r->timeout; }

static void tt_net_connect_within(int64_t handle, double patience, int line) {
    (void)line;
    tt_net_of(handle)->patience = patience;
}

static void tt_net_run(int64_t handle, int line) {
    tt_net_req *r = tt_net_of(handle);
    while (!tt_interrupted(line)) {
        int want = tt_net_advance(r);
        if (want == TT_NET_DONE) return;
        struct pollfd probe = {tt_net_fd(r), want == TT_NET_WRITE ? POLLOUT : POLLIN, 0};
        double most = tt_net_patient(r);
        int ms = most < 0 ? -1 : tt_near_int(ceil(most * 1000));
        int ready = TT_WAITED(poll(&probe, 1, ms));
        while (ready < 0 && errno == EINTR && !tt_interrupted(line)) ready = TT_WAITED(poll(&probe, 1, ms));
        if (tt_unwinding || tt_interrupted(line)) return;
        if (ready < 0) tt_net_fail_errno(r, TT_NE_READ, errno);
        if (ready == 0) tt_net_expired(r);
    }
}

static tt_str tt_net_buf_str(tt_net_buf *out) {
    tt_str s = tt_str_new(out->ptr != NULL ? out->ptr : "", out->len);
    tt_net_clear(out);
    return s;
}

static tt_str tt_net_latin1(const char *p, int64_t n) {
    tt_net_buf out = {NULL, 0, 0};
    for (int64_t i = 0; i < n; i++) {
        unsigned char c = (unsigned char)p[i];
        char pair[2] = {(char)(0xC0 | (c >> 6)), (char)(0x80 | (c & 0x3F))};
        if (c < 0x80) tt_net_put(&out, p + i, 1);
        else tt_net_put(&out, pair, 2);
    }
    return tt_net_buf_str(&out);
}

static tt_str tt_net_cstr(const char *text) {
    return tt_net_latin1(text != NULL ? text : "", text != NULL ? (int64_t)strlen(text) : 0);
}

static int64_t tt_net_error(int64_t handle, int line) {
    (void)line;
    return tt_net_of(handle)->error;
}

static int64_t tt_net_status(int64_t handle, int line) {
    (void)line;
    return tt_net_of(handle)->head.status;
}

static tt_str tt_net_error_text(int64_t handle, int line) {
    (void)line;
    const tt_net_req *r = tt_net_of(handle);
    const char *said = r->error_text;
    if (r->error == TT_NE_HEADER) return tt_net_latin1(said, (int64_t)strlen(said));
    return tt_outside_said(said ? said : "");
}

static tt_str tt_net_reason(int64_t handle, int line) {
    (void)line;
    return tt_net_cstr(tt_net_of(handle)->head.reason);
}

static tt_str tt_net_headers(int64_t handle, int line) {
    (void)line;
    const tt_net_buf *h = &tt_net_of(handle)->head.headers;
    return tt_net_latin1(h->ptr != NULL ? h->ptr : "", h->len > 0 ? h->len - 1 : 0);
}

static tt_bytes tt_net_body(int64_t handle, int line) {
    (void)line;
    tt_net_buf *b = &tt_net_of(handle)->raw;
    if (b->len <= 1) return tt_bytes_new(b->ptr != NULL ? b->ptr : "", b->len);
    tt_bytes whole = {tt_realloc(b->ptr, (size_t)b->len), b->len, b->len};
    *b = (tt_net_buf){NULL, 0, 0};
    return whole;
}

static bool tt_net_json_fits(tt_str *text, int line) {
    (void)line;
    return !tt_json_has_token(text->ptr, text->len);
}

static tt_str tt_net_final_url(int64_t handle, int line) {
    tt_net_req *r = tt_net_of(handle);
    tt_net_buf out = {NULL, 0, 0};
    if (r->url.host != NULL) {
        tt_net_place(&r->url, &out, r->client->style);
        tt_net_put_text(&out, r->url.target);
        if (r->url.fragment != NULL) tt_net_put_text(&out, r->url.fragment);
    }
    tt_str url = tt_outside_str(out.ptr ? out.ptr : "", out.len, line);
    tt_net_clear(&out);
    return url;
}

static void tt_net_note(int64_t client, int64_t slot, tt_str *text, int line) {
    (void)line;
    tt_net_client *c = tt_net_held(client);
    if (c == NULL) return;
    tt_drop_str(&c->notes[slot]);
    c->notes[slot] = tt_copy_str(text);
}

static tt_str tt_net_noted(int64_t client, int64_t slot, int line) {
    (void)line;
    tt_net_client *c = tt_net_held(client);
    return c != NULL ? tt_copy_str(&c->notes[slot]) : tt_no_str();
}

static bool tt_net_verifies(int64_t client, int line) {
    (void)line;
    tt_net_client *c = tt_net_held(client);
    return c == NULL || c->way->verify;
}

static tt_net_way *tt_net_way_next(tt_net_client *c) {
    tt_net_way *was = c->way, *next = tt_alloc(sizeof(tt_net_way));
    *next = (tt_net_way){.refs = 1, .verify = was->verify, .nameless = was->nameless};
    next->trusted = tt_net_twin(was->trusted);
    for (int i = 0; i < 2; i++) tt_net_url_copy(&next->proxies[i], &was->proxies[i]);
    tt_net_flush(c);
    tt_net_way_drop(was);
    c->way = next;
    return next;
}

static void tt_net_verify(int64_t client, bool verify, int line) {
    (void)line;
    tt_net_client *c = tt_net_held(client);
    if (c != NULL && c->way->verify != verify) tt_net_way_next(c)->verify = verify;
}

static void tt_net_trust(int64_t client, tt_str *place, int line) {
    tt_net_client *c = tt_net_held(client);
    if (c == NULL) return;
    char *next = place->len == 0 ? NULL : tt_path_cstr(place, line);
    if (tt_net_alike(next, c->way->trusted)) {
        tt_free(next);
        return;
    }
    tt_net_way *way = tt_net_way_next(c);
    tt_free(way->trusted);
    way->trusted = next;
}

static void tt_net_names(int64_t client, bool names, int line) {
    (void)line;
    tt_net_client *c = tt_net_held(client);
    if (c != NULL && c->way->nameless == names) tt_net_way_next(c)->nameless = !names;
}

static bool tt_net_url_same(const tt_net_url *a, const tt_net_url *b) {
    return a->port == b->port && tt_net_alike(a->host, b->host) && tt_net_alike(a->userinfo, b->userinfo);
}

static tt_str tt_net_proxy(int64_t client, bool secure, tt_str *url, int line) {
    (void)line;
    tt_net_client *c = tt_net_held(client);
    char why[200] = "";
    if (c == NULL) return tt_no_str();
    tt_net_url next = {0};
    if (url->len > 0) tt_net_url_parse(url->ptr, url->len, &next, why, sizeof why, c->style);
    if (why[0] == 0 && next.host != NULL && next.secure) {
        snprintf(why, sizeof why, "a proxy is reached over http://, and this one is https://%.120s", next.host);
    }
    if (why[0] != 0) tt_net_url_clear(&next);
    if (tt_net_url_same(&next, &c->way->proxies[secure])) {
        tt_net_url_clear(&next);
        return tt_outside_said(why);
    }
    tt_net_url *held = &tt_net_way_next(c)->proxies[secure];
    tt_net_url_clear(held);
    *held = next;
    return tt_outside_said(why);
}

#ifdef TT_MODULE
static bool tt_py_soon(const void *borrows, bool exclusive);

static bool tt_net_login_away(const tt_net_client *c) {
    TT_EACH_MARK(m) {
        if (m->what == TT_HOLDS && m->at == &c->login && m->thread != tt_me()) return true;
    }
    return false;
}
#endif

static bool tt_net_keeps(int64_t client, int line) {
    (void)line;
    tt_net_client *c = tt_net_held(client);
#ifdef TT_MODULE
    while (c != NULL && tt_net_login_away(c)) {
        if (!tt_py_soon(&c->login, true)) {
            tt_py_pass();
            return false;
        }
        c = tt_net_held(client);
    }
#endif
    return c != NULL && c->login != NULL;
}

static void tt_net_login_keep(int64_t client, void *login, void (*drop)(void *)) {
    tt_net_client *c = tt_net_held(client);
    if (c == NULL || c->closed) {
        tt_net_login_end(login, drop);
        return;
    }
    tt_net_login_clear(c);
    c->login = login;
    c->drop_login = drop;
}

static void *tt_net_login_lend(int64_t client) {
    tt_net_client *c = tt_net_held(client);
    void *login = c->login;
    c->login = NULL;
    c->lent = true;
    c->refs++;
#ifdef TT_MODULE
    tt_mark_add(TT_HOLDS, &c->login);
#endif
    return login;
}

static void tt_net_login_back(int64_t client, void *login, void (*drop)(void *)) {
    tt_net_client *c = tt_net_held(client);
#ifdef TT_MODULE
    tt_mark_end(TT_HOLDS, &c->login);
#endif
    if (c->lent) tt_net_login_keep(client, login, drop);
    else tt_net_login_end(login, drop);
    tt_net_unpin(c);
}

static tt_str tt_net_cookies_text(const tt_net_cookie *jar) {
    tt_net_buf out = {NULL, 0, 0};
    for (; jar != NULL; jar = jar->next) {
        const char *parts[] = {jar->name, jar->value != NULL ? jar->value : "", jar->domain, jar->path};
        for (int i = 0; i < 4; i++) {
            tt_net_put_text(&out, parts[i]);
            tt_net_put(&out, "\x02", 1);
        }
        char rest[40];
        snprintf(rest, sizeof rest, "%lld\x02%d\n", (long long)jar->expires, jar->secure);
        tt_net_put_text(&out, rest);
    }
    tt_str text = tt_net_latin1(out.ptr != NULL ? out.ptr : "", out.len);
    tt_net_clear(&out);
    return text;
}

static tt_str tt_net_jar(int64_t client, int line) {
    (void)line;
    tt_net_client *c = tt_net_held(client);
    return tt_net_cookies_text(c != NULL ? c->cookies : NULL);
}

static tt_str tt_net_cookies(int64_t handle, int line) {
    (void)line;
    tt_net_req *r = tt_net_of(handle);
    tt_net_cookie *given = NULL;
    const tt_net_buf *h = &r->head.headers;
    if (h->ptr != NULL && r->url.host != NULL) tt_net_cookies_read(&given, h->ptr, r->url.host, r->url.target);
    tt_str text = tt_net_cookies_text(given);
    tt_net_cookies_free(given);
    return text;
}

static void tt_net_jar_set(int64_t client, tt_str *name, tt_str *value, tt_str *domain, tt_str *path, int line) {
    (void)line;
    tt_net_client *c = tt_net_held(client);
    if (c == NULL) return;
    tt_str *given[4] = {name, value, domain, path};
    char *held[4];
    for (int i = 0; i < 4; i++) held[i] = tt_net_latin(given[i]).ptr;
    tt_net_cookie_put(&c->cookies, tt_net_cookie_new(held[0], held[1], held[2], held[3]), true);
}

static void tt_net_jar_clear(int64_t client, int line) {
    (void)line;
    tt_net_client *c = tt_net_held(client);
    if (c == NULL) return;
    tt_net_cookies_free(c->cookies);
    c->cookies = NULL;
}

static void tt_net_signed(int64_t handle, tt_str *headers, int line) {
    (void)line;
    tt_net_req *r = tt_net_of(handle);
    tt_free(r->headers);
    tt_free(r->login);
    r->headers = tt_net_latin(headers).ptr;
    r->login = NULL;
}

static tt_net_req *tt_net_known(int64_t handle) {
    tt_net_req *r = tt_net_reqs;
    while (r != NULL && (int64_t)(intptr_t)r != handle) r = r->next;
    return r;
}

static bool tt_net_answer(int64_t handle, tt_str *login, int line) {
    (void)line;
    tt_net_req *r = tt_net_known(handle);
    if (r == NULL || r->phase != TT_NP_DONE || r->error != TT_NE_NONE) return false;
    tt_free(r->answer);
    r->answer = login->len > 0 ? tt_net_latin(login).ptr : NULL;
    tt_net_reset(r);
    r->reused = r->retried = false;
    r->phase = TT_NP_START;
    return true;
}

static bool tt_net_hop(int64_t handle, int line) {
    (void)line;
    tt_net_req *r = tt_net_of(handle);
    const char *loc = NULL;
    int64_t n = 0;
    r->follow = true;
    bool leads = r->error == TT_NE_NONE && r->head.headers.ptr != NULL && tt_net_redirecting(r, &loc, &n);
    r->follow = false;
    if (leads) tt_net_redirect(r, loc, n);
    return leads;
}

static tt_str tt_net_method(int64_t handle, int line) {
    (void)line;
    tt_net_req *r = tt_net_known(handle);
    return tt_net_cstr(r != NULL ? r->method : NULL);
}

static tt_str tt_net_code(tt_bytes *login, int line) {
    (void)line;
    tt_net_buf plain = {NULL, 0, 0};
    tt_net_put(&plain, login->ptr, login->len);
    tt_net_buf out = tt_net_coded(&plain);
    return tt_net_buf_str(&out);
}

static tt_str tt_net_basic(tt_str *user, tt_str *password, int line) {
    (void)line;
    tt_net_buf plain = {NULL, 0, 0};
    tt_net_put(&plain, user->ptr, user->len);
    tt_net_put(&plain, ":", 1);
    tt_net_put(&plain, password->ptr, password->len);
    tt_net_buf out = tt_net_coded(&plain);
    return tt_net_buf_str(&out);
}
