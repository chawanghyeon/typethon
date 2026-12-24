static void tt_net_free_all(void);

static tt_net_client *tt_net_client_of(int64_t handle) {
    for (tt_net_client *c = tt_net_clients; c != NULL; c = c->next) {
        if ((int64_t)(intptr_t)c == handle) return c;
    }
    return NULL;
}

static void tt_net_flush(tt_net_client *c) {
    while (c->idle != NULL) {
        tt_net_conn *old = c->idle;
        c->idle = old->next;
        tt_net_conn_close(old);
    }
}

static void tt_net_client_drop(tt_net_client *c) {
    tt_net_client **link = &tt_net_clients;
    while (*link != c) link = &(*link)->next;
    *link = c->next;
    tt_net_flush(c);
    tt_net_cookies_free(c->cookies);
    tt_hc_tls_context_free(c->ctx);
    tt_free(c);
}

static int64_t tt_net_open_client(bool verify, int64_t style, tt_str *cookies, int line) {
    (void)line;
    tt_net_client *c = tt_alloc(sizeof(tt_net_client));
    *c = (tt_net_client){NULL, NULL, verify, false, 0, (int)style, NULL, tt_net_clients};
    tt_net_cookies_add(&c->cookies, cookies);
    tt_net_clients = c;
    tt_on_exit(tt_net_free_all);
    signal(SIGPIPE, SIG_IGN);
    return (int64_t)(intptr_t)c;
}

static void tt_net_close_client(int64_t handle, int line) {
    (void)line;
    tt_net_client *c = tt_net_client_of(handle);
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
    tt_free(r->error_text);
    tt_free(r->extra);
    tt_net_clear(&r->body);
    tt_net_clear(&r->out);
    tt_net_clear(&r->in);
    tt_net_clear(&r->raw);
    tt_net_head_clear(&r->head);
    tt_net_client *c = r->client;
    tt_free(r);
    if (c != NULL && --c->refs == 0 && c->closed) tt_net_client_drop(c);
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

static int64_t tt_net_start(int64_t client, tt_str *method, tt_str *url, tt_str *headers, tt_str *cookies,
                            tt_bytes *body, double timeout, bool follow, int64_t max_redirects, int line) {
    (void)line;
    tt_net_req *r = tt_alloc(sizeof(tt_net_req));
    memset(r, 0, sizeof *r);
    r->fd = -1;
    r->method = tt_net_dup(method->ptr, method->len);
    r->headers = tt_net_dup(headers->ptr, headers->len);
    tt_net_put(&r->body, body->ptr, body->len);
    r->timeout = timeout;
    r->follow = follow;
    r->max_redirects = max_redirects;
    r->next = tt_net_reqs;
    tt_net_reqs = r;
    tt_net_client *c = tt_net_client_of(client);
    if (c == NULL || c->closed) {
        tt_net_fail(r, TT_NE_CLOSED, "Cannot send a request, as the client has been closed.");
        return (int64_t)(intptr_t)r;
    }
    r->client = c;
    c->refs++;
    r->jar = tt_net_cookies_copy(c->cookies);
    tt_net_cookies_add(&r->jar, cookies);
    char why[200];
    char *text = tt_net_dup(url->ptr, url->len);
    int kind = tt_net_url_parse(text, url->len, &r->url, why, sizeof why, c->style);
    tt_free(text);
    if (kind != TT_NE_NONE) tt_net_fail(r, kind, why);
    else tt_net_login(r);
    return (int64_t)(intptr_t)r;
}

static void tt_net_run(int64_t handle, int line) {
    tt_net_req *r = tt_net_of(handle);
    while (!tt_interrupted(line)) {
        int want = tt_net_advance(r);
        if (want == TT_NET_DONE) return;
        struct pollfd probe = {tt_net_fd(r), want == TT_NET_WRITE ? POLLOUT : POLLIN, 0};
        int ms = r->timeout < 0 ? -1 : r->timeout > 86400 ? 86400000 : (int)(r->timeout * 1000);
        int ready = poll(&probe, 1, ms);
        while (ready < 0 && errno == EINTR && !tt_interrupts) ready = poll(&probe, 1, ms);
        if (tt_interrupted(line)) return;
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
    return tt_net_cstr(tt_net_of(handle)->error_text);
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
    (void)line;
    tt_net_req *r = tt_net_of(handle);
    tt_net_buf out = {NULL, 0, 0};
    if (r->url.host != NULL) {
        tt_net_origin(&r->url, &out);
        tt_net_put_text(&out, r->url.target);
    }
    return tt_net_buf_str(&out);
}
