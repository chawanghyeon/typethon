static int64_t tt_http_fill(tt_hconn *c) {
    if (c->in_pos > 0) {
        int64_t rest = c->in_len - c->in_pos;
        if (rest > 0) memmove(c->in, c->in + c->in_pos, (size_t)rest);
        c->scan = c->scan > c->in_pos ? c->scan - c->in_pos : 0;
        c->in_len = rest;
        c->in_pos = 0;
    }
    if (c->in_cap - c->in_len < TT_HTTP_READ) {
        c->in_cap = tt_grown(c->in_cap, c->in_len + TT_HTTP_READ, 4096);
        c->in = tt_realloc(c->in, (size_t)c->in_cap);
    }
    for (;;) {
        ssize_t n = read(c->fd, c->in + c->in_len, tt_io_most(c->in_cap - c->in_len));
        if (n > 0) {
            c->in_len += n;
            c->spent += n;
            return n;
        }
        if (n == 0) return 0;
        if (errno == EINTR) continue;
        return errno == EAGAIN || errno == EWOULDBLOCK ? -1 : -2;
    }
}

static bool tt_conn_spent(tt_hconn *c) {
    if (c->spent < TT_HTTP_TURN) return false;
    tt_task_wake(&c->task);
    return true;
}

static int tt_conn_block(tt_hconn *c, tt_task *self, bool for_write) {
    int64_t now = tt_loop_now();
    if (now >= c->deadline) return -1;
    int tried = tt_fd_tried(c->fd, for_write, self, false);
    if (tried != 0) return tried > 0 ? 0 : -1;
    if (!c->timer_on || c->timer.due > c->deadline || now >= c->timer.due) {
        c->timer = (tt_sleep){.due = c->deadline, .armed = false};
        c->timer_on = true;
        tt_sleep_poll(&c->timer, self);
    }
    return 1;
}

static void tt_conn_stall(tt_hconn *c) { c->deadline = tt_loop_now() + tt_http_stall; }

static void tt_conn_received(tt_hconn *c, int64_t n) {
    int64_t latest = tt_loop_now() + tt_http_stall, earned = c->deadline + n * TT_HTTP_BYTE_NS;
    if (!c->started) c->deadline = latest;
    else if (c->hp != TT_HP_HEAD) c->deadline = earned < latest ? earned : latest;
    c->started = true;
}

static int tt_conn_wait(tt_hconn *c, tt_task *self, bool for_write) {
    int blocked = tt_conn_block(c, self, for_write);
    return blocked == 0 ? TT_CONN_STEP : blocked < 0 ? TT_CONN_END : TT_CONN_WAIT;
}

static void tt_http_lower(tt_text *t, const char *p, int64_t n) {
    char chunk[64];
    while (n > 0) {
        int64_t k = n < (int64_t)sizeof chunk ? n : (int64_t)sizeof chunk;
        for (int64_t i = 0; i < k; i++) chunk[i] = (char)tt_tolower((unsigned char)p[i]);
        tt_text_put(t, chunk, (size_t)k);
        p += k;
        n -= k;
    }
}

static void tt_http_simple(tt_hconn *c, int status, const char *msg, bool chunked) {
    tt_text *out = &c->out;
    size_t n = strlen(msg);
    tt_http_status_line(out, status);
    tt_http_put(out, "content-type: text/plain; charset=utf-8\r\n");
    if (!chunked) {
        tt_http_putf(out, "content-length: %zu\r\nconnection: close\r\n\r\n%s", n, msg);
    } else if (c->http10) {
        tt_http_put(out, "connection: close\r\n\r\n");
        if (!c->head_only) tt_http_put(out, msg);
    } else {
        tt_http_put(out, "connection: close\r\ntransfer-encoding: chunked\r\n\r\n");
        if (!c->head_only) tt_http_putf(out, "%zx\r\n%s\r\n0\r\n\r\n", n, msg);
    }
    c->keep = false;
}

static void tt_http_access(tt_hconn *c, int status) {
    static const char versions[] = " HTTP/";
    tt_request *r = &c->req;
    tt_text line = {0};
    if (!tt_http_access_log) return;
    bool color = tt_http_tty(1);
    tt_http_prefix(&line, "INFO", 1);
    tt_http_client(&line, r);
    tt_text_put(&line, r->method.ptr, (size_t)r->method.len);
    tt_text_put(&line, " ", 1);
    tt_url_quote(r->path.ptr, r->path.len, "/", &line);
    if (r->query.len > 0) {
        tt_text_put(&line, "?", 1);
        tt_text_put(&line, r->query.ptr, (size_t)r->query.len);
    }
    tt_text_put(&line, versions, sizeof versions - 1);
    tt_text_put(&line, r->version.ptr, (size_t)r->version.len);
    tt_http_put(&line, "\" ");
    int shade = status / 100 == 2 ? 32 : status / 100 == 3 ? 33 : status / 100 == 4 ? 31 : status / 100 == 5 ? 91 : 37;
    if (color) tt_http_putf(&line, "\x1b[%dm", shade);
    tt_http_putf(&line, "%d %s", status, tt_http_phrase(status));
    if (color) tt_http_put(&line, "\x1b[0m");
    tt_http_put(&line, "\n");
    tt_http_emit(1, &line);
}

typedef struct {
    int64_t length;
    bool coded, closing, bare;
} tt_framing;

static bool tt_http_framing(const tt_response *r, tt_framing *f) {
    *f = (tt_framing){.length = -1, .bare = r->status == 204 || r->status == 304};
    for (int64_t i = 0, n = r->header_count; i < n; i++) {
        const tt_header *h = &r->headers[i];
        const tt_str *v = &h->value;
        if (!tt_http_token(h->name.ptr, h->name.len) || !tt_http_text(v->ptr, v->len)) return false;
        if (tt_http_named(h, "content-length")) {
            int64_t length = tt_http_digits(v->ptr, v->len);
            if (length < 0 || (f->length >= 0 && f->length != length)) return false;
            f->length = length;
        } else if (tt_http_named(h, "transfer-encoding")) {
            if (f->coded || !tt_http_ieq(v->ptr, v->len, "chunked")) return false;
            f->coded = true;
        } else if (tt_http_named(h, "connection")) {
            f->closing = f->closing || tt_http_has_token(v->ptr, v->len, "close");
        }
    }
    return true;
}

static int tt_http_body_mode(tt_hconn *c, bool open) {
    if (c->head_only) return TT_SB_EMPTY;
    if (!open) return TT_SB_LENGTH;
    return c->http10 ? TT_SB_CLOSE : TT_SB_CHUNKED;
}

static bool tt_http_reply_head(tt_hconn *c) {
    tt_response *r = &c->resp;
    tt_text *out = &c->out;
    tt_framing f;
    bool forced = c->close_req || c->http10, sized = false;
    if (r->status < 200 || r->status > 599 || !tt_http_framing(r, &f)) return false;
    bool open = !f.bare && (f.coded || f.length < 0);
    tt_http_status_line(out, r->status);
    for (int64_t i = 0, count = r->header_count; i < count; i++) {
        const tt_header *h = r->headers + i;
        bool length = tt_http_named(h, "content-length");
        if (length && (open || sized)) continue;
        if (open && tt_http_named(h, "transfer-encoding")) continue;
        if (forced && tt_http_named(h, "connection")) continue;
        sized = sized || length;
        tt_http_lower(out, h->name.ptr, h->name.len);
        tt_http_put(out, ": ");
        tt_text_put(out, h->value.ptr, (size_t)h->value.len);
        tt_http_put(out, "\r\n");
    }
    c->st.left = open || f.bare ? 0 : f.length;
    c->st.body = tt_http_body_mode(c, open);
    if (open && !c->http10) tt_http_put(out, "Transfer-Encoding: chunked\r\n");
    if (forced) tt_http_put(out, "Connection: close\r\n");
    if (forced || f.closing) c->keep = false;
    tt_http_put(out, "\r\n");
    return true;
}

static bool tt_http_reply_body(tt_hconn *c, const char *p, int64_t n) {
    tt_stream *s = &c->st;
    if (n <= 0 || s->body == TT_SB_EMPTY) return true;
    if (s->body == TT_SB_LENGTH) {
        if (n > s->left) return false;
        s->left -= n;
    }
    if (s->body == TT_SB_CHUNKED) tt_http_putf(&c->out, "%llx\r\n", (unsigned long long)n);
    tt_text_put(&c->out, p, (size_t)n);
    if (s->body == TT_SB_CHUNKED) tt_http_put(&c->out, "\r\n");
    return true;
}

static bool tt_http_reply_end(tt_hconn *c) {
    tt_stream *s = &c->st;
    if (s->body == TT_SB_CHUNKED) tt_http_put(&c->out, "0\r\n\r\n");
    return s->body != TT_SB_LENGTH || s->left == 0;
}

static bool tt_http_frame(tt_hconn *c) {
    tt_response *r = &c->resp;
    if (!tt_http_reply_head(c)) return false;
    if (r->status == 204 || r->status == 304) return true;
    return tt_http_reply_body(c, r->body.ptr, r->body.len) && tt_http_reply_end(c);
}

static void tt_http_answer(tt_hconn *c, bool raised) {
    c->out.len = 0;
    if (!raised && tt_http_frame(c)) {
        tt_http_access(c, c->resp.status);
        return;
    }
    if (!raised) tt_http_log("ERROR", "The application sent an invalid response");
    c->out.len = 0;
    tt_http_simple(c, 500, "Internal Server Error", true);
    tt_http_access(c, 500);
}

static int tt_conn_fail(tt_hconn *c, int status) {
    c->out.len = 0;
    tt_http_simple(c, status, status == 400 ? "Invalid HTTP request received." : tt_http_phrase(status), false);
    tt_http_body_drop(c);
    c->phase = TT_PH_WRITE;
    c->out_pos = 0;
    tt_conn_stall(c);
    return TT_CONN_STEP;
}

static int tt_conn_dispatch(tt_hconn *c) {
    tt_request *r = &c->req;
    r->body = tt_text_take(&c->body);
    r->client_host = c->peer;
    r->client_port = c->client_port;
    r->scheme = tt_ascii_view("http", 4);
    tt_proxy_apply(r);
    c->keep = !c->close_req && !c->http10 && !tt_loop_stopping();
    if (tt_http_sockets && !r->cut && tt_http_sockets->upgrade(c)) return TT_CONN_STEP;
    c->phase = TT_PH_APP;
    c->app_live = false;
    return TT_CONN_STEP;
}

static int tt_conn_read(tt_hconn *c, tt_task *self) {
    for (;;) {
        bool head = c->hp == TT_HP_HEAD;
        int state = tt_http_parse(c);
        if (state < 0) return tt_conn_fail(c, -state);
        if (state > 0) return tt_conn_dispatch(c);
        if (head && c->hp != TT_HP_HEAD) tt_conn_stall(c);
        if (tt_loop_stopping() && !c->started) return TT_CONN_END;
        int64_t n = c->idle ? -1 : tt_http_fill(c);
        c->idle = false;
        if (n > 0) {
            tt_conn_received(c, n);
            if (tt_conn_spent(c)) return TT_CONN_WAIT;
            continue;
        }
        if (n == 0 || n < -1) return TT_CONN_END;
        int w = tt_conn_wait(c, self, false);
        if (w != TT_CONN_STEP) return w;
    }
}

static void tt_conn_begin(tt_hconn *c) {
    c->resp = (tt_response){.status = 200, .body = tt_no_str()};
    c->app = tt_srv.app(&c->req, &c->resp);
    c->app_live = true;
}

static bool tt_conn_poll_app(tt_hconn *c, tt_task *self) {
    tt_task *t = c->app;
    tt_stream *s = &c->st;
    bool cancel = s->gone && s->state == TT_ST_OPEN && !s->cancel_set;
    if (cancel) self->cancelling = true;
    bool done = t == NULL || t->poll(t->frame, self);
    if (cancel) {
        s->cancel_set = !self->cancelling;
        self->cancelling = false;
    }
    return done;
}

static bool tt_conn_poll(void *frame, tt_task *self);
static void tt_conn_drop(void *frame);

static tt_hconn *tt_conn_take(int fd, int port, tt_str peer) {
    tt_hconn *c = tt_srv.pool;
    if (c) tt_srv.pool = c->next;
    else c = tt_alloc(sizeof(tt_hconn));
    memset(c, 0, sizeof *c);
    c->task = (tt_task){.poll = tt_conn_poll, .drop = tt_conn_drop, .frame = c, .state = TT_TASK_READY};
    c->fd = fd;
    c->client_port = port;
    c->peer = peer;
    c->next = tt_srv.active;
    if (c->next) c->next->prev = c;
    tt_srv.active = c;
    tt_srv.live++;
    return c;
}

static void tt_conn_part(tt_hconn *c) {
    tt_hconn *n = tt_conn_take(c->fd, c->client_port, tt_str_new(c->peer.ptr, c->peer.len));
    tt_fd_cancel(c->fd, false, &c->task);
    tt_fd_cancel(c->fd, true, &c->task);
    tt_sleep_cancel(&c->st.ping);
    n->in = c->in;
    n->in_len = c->in_len;
    n->in_pos = c->in_pos;
    n->in_cap = c->in_cap;
    n->scan = c->scan;
    n->out = c->out;
    n->out_pos = c->out_pos;
    n->keep = c->keep;
    n->phase = TT_PH_WRITE;
    c->in = NULL;
    c->in_len = c->in_pos = c->in_cap = c->scan = c->out_pos = 0;
    c->out = (tt_text){0};
    c->fd = -1;
    tt_conn_stall(n);
    tt_task_spawn(&n->task);
}

static int tt_conn_app(tt_hconn *c, tt_task *self) {
    if (!c->app_live) tt_conn_begin(c);
    tt_task *t = c->app;
    tt_stream_probe(c);
    if (!tt_conn_poll_app(c, self)) {
        if (c->st.state == TT_ST_OPEN) return tt_stream_wait(c, self);
        if (c->st.state == TT_ST_DONE && c->fd >= 0 && !c->st.gone) tt_conn_part(c);
        return TT_CONN_WAIT;
    }
    bool raised = tt_unwinding && !(c->st.gone && tt_ended_cancelled());
    tt_http_report_raised();
    if (t && t->drop) t->drop(t->frame);
    c->app = NULL;
    if (c->fd < 0) return TT_CONN_END;
    if (c->st.state != TT_ST_NONE) return tt_stream_finish(c, raised);
    tt_http_answer(c, raised);
    c->phase = TT_PH_WRITE;
    c->out_pos = 0;
    tt_conn_stall(c);
    return TT_CONN_STEP;
}

static void tt_conn_slim(tt_hconn *c) {
    if (c->in_pos == c->in_len) c->in_pos = c->in_len = c->scan = 0;
    if (c->in_len == 0 && c->in_cap > TT_STREAM_HOLD) {
        tt_free(c->in);
        c->in = NULL;
        c->in_cap = 0;
    }
    if (c->out.len == 0 && c->out.cap > TT_STREAM_HOLD) {
        tt_free(c->out.ptr);
        c->out = (tt_text){0};
    }
}

static int tt_conn_next(tt_hconn *c) {
    c->spent += TT_HTTP_COST;
    tt_http_req_drop(c);
    tt_http_resp_drop(c);
    c->st = (tt_stream){0};
    c->out.len = 0;
    c->out_pos = 0;
    if (!c->keep || tt_loop_stopping()) {
        shutdown(c->fd, SHUT_WR);
        c->phase = TT_PH_LINGER;
        c->deadline = tt_loop_now() + TT_HTTP_LINGER_NS;
        return TT_CONN_STEP;
    }
    tt_conn_slim(c);
    tt_http_req_start(c);
    c->phase = TT_PH_READ;
    c->started = c->in_len > c->in_pos;
    c->idle = !c->started;
    c->deadline = tt_loop_now() + (c->started ? tt_http_stall : TT_HTTP_IDLE_NS);
    return TT_CONN_STEP;
}

static bool tt_http_full(ssize_t n) { return n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK); }

static int tt_conn_push(tt_hconn *c) {
    ssize_t n;
    do n = write(c->fd, c->out.ptr + c->out_pos, tt_io_most(c->out.len - c->out_pos));
    while (n < 0 && errno == EINTR);
    if (n > 0) c->out_pos += n;
    if (n > 0) c->spent += n;
    return n > 0 ? 1 : tt_http_full(n) ? 0 : -1;
}

static void tt_conn_settle(tt_hconn *c) {
    int64_t rest = (int64_t)c->out.len - c->out_pos;
    if (rest > 0 && (c->out_pos < TT_STREAM_HOLD || c->out_pos < rest)) return;
    if (rest > 0) memmove(c->out.ptr, c->out.ptr + c->out_pos, (size_t)rest);
    c->out.len = (size_t)rest;
    c->out_pos = 0;
}

static int tt_conn_write(tt_hconn *c, tt_task *self) {
    while (c->out_pos < (int64_t)c->out.len) {
        int pushed = tt_conn_push(c);
        if (pushed > 0) {
            tt_conn_stall(c);
            if (!tt_conn_spent(c)) continue;
            return TT_CONN_WAIT;
        }
        if (pushed < 0) return TT_CONN_END;
        int w = tt_conn_wait(c, self, true);
        if (w != TT_CONN_STEP) return w;
    }
    return tt_conn_next(c);
}

static int tt_conn_linger(tt_hconn *c, tt_task *self) {
    char sink[4096];
    for (;;) {
        ssize_t n = read(c->fd, sink, sizeof sink);
        if (n > 0) {
            c->lingered += n;
            if (c->lingered > ((int64_t)1 << 20)) return TT_CONN_END;
            continue;
        }
        if (n == 0 || (errno != EINTR && errno != EAGAIN && errno != EWOULDBLOCK)) return TT_CONN_END;
        if (errno == EINTR) continue;
        if (tt_loop_stopping()) return TT_CONN_END;
        int w = tt_conn_wait(c, self, false);
        if (w != TT_CONN_STEP) return w;
    }
}

static void tt_conn_release(tt_hconn *c) {
    if (c->fd >= 0) close(c->fd);
    c->fd = -1;
    tt_http_req_drop(c);
    tt_http_resp_drop(c);
    if (tt_http_sockets) tt_http_sockets->release(c);
    tt_free(c->in);
    tt_free(c->head);
    tt_free(c->req.headers);
    tt_free(c->body.ptr);
    tt_free(c->out.ptr);
    tt_drop_str(&c->peer);
    c->in = c->head = NULL;
    c->head_cap = c->req_cap = 0;
    c->req.headers = NULL;
    c->body = c->out = (tt_text){0};
    c->peer = (tt_str){0};
    if (c->prev) c->prev->next = c->next;
    else tt_srv.active = c->next;
    if (c->next) c->next->prev = c->prev;
    c->next = tt_srv.pool;
    tt_srv.pool = c;
    tt_srv.live--;
    if (tt_loop_stopping()) tt_task_wake(&tt_srv.task);
}

static void tt_conn_drop(void *frame) {
    tt_hconn *c = frame;
    tt_task *t = c->app;
    c->app = NULL;
    if (t && t->drop) t->drop(t->frame);
    tt_conn_release(c);
}

static int tt_conn_phase(tt_hconn *c, tt_task *self) {
    if (c->phase == TT_PH_READ) return tt_conn_read(c, self);
    if (c->phase == TT_PH_APP) return tt_conn_app(c, self);
    if (c->phase == TT_PH_WRITE) return tt_conn_write(c, self);
    if (c->phase == TT_PH_SOCKET) return tt_http_sockets->poll(c, self);
    return tt_conn_linger(c, self);
}

static bool tt_conn_cut(tt_hconn *c) { return c->cut && c->app == NULL; }

static bool tt_conn_poll(void *frame, tt_task *self) {
    tt_hconn *c = frame;
    int r = TT_CONN_STEP;
    c->spent = 0;
    while (r == TT_CONN_STEP && !tt_conn_cut(c)) {
        r = tt_conn_phase(c, self);
        if (r == TT_CONN_STEP && tt_conn_spent(c)) r = TT_CONN_WAIT;
    }
    if (r != TT_CONN_END && !tt_conn_cut(c)) return false;
    if (r != TT_CONN_END && c->fd >= 0 && c->out_pos < (int64_t)c->out.len) tt_conn_push(c);
    tt_conn_release(c);
    return true;
}

static void tt_http_adopt(int fd, struct sockaddr_storage *ss) {
    char host[INET6_ADDRSTRLEN + 1];
    int one = 1;
    if (tt_srv.live >= tt_http_max_conns) {
        long long refused = tt_http_rarely(&tt_srv.refused), open = tt_srv.live;
        close(fd);
        if (refused) tt_http_log("WARNING", "Refused %lld connection(s): %lld are open", refused, open);
        return;
    }
    tt_sock_nonblock(fd);
    setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
    int port = tt_sock_address(ss, host, sizeof host);
    tt_hconn *c = tt_conn_take(fd, port, tt_outside_said(host));
    tt_http_req_start(c);
    c->deadline = tt_loop_now() + TT_HTTP_IDLE_NS;
    tt_task_spawn(&c->task);
}

static int tt_http_accept_all(void) {
    for (int accepted = 0; accepted < 64;) {
        struct sockaddr_storage ss;
        socklen_t len = sizeof ss;
        int fd = accept(tt_srv.listen_fd, (struct sockaddr *)&ss, &len);
        if (fd >= 0) {
            tt_http_adopt(fd, &ss);
            accepted++;
        } else if (errno != EINTR && errno != ECONNABORTED) {
            return errno == EAGAIN || errno == EWOULDBLOCK ? 0 : errno;
        }
    }
    return 0;
}

static bool tt_http_listen(void) {
    struct addrinfo hints = {.ai_family = AF_UNSPEC, .ai_socktype = SOCK_STREAM, .ai_flags = AI_PASSIVE};
    struct addrinfo *found = NULL;
    char service[16], text[128];
    int fail = EADDRNOTAVAIL, on = 1;
    snprintf(service, sizeof service, "%d", tt_srv.port);
    if (getaddrinfo(tt_srv.host, service, &hints, &found) != 0) found = NULL;
    for (struct addrinfo *ai = found; ai != NULL && tt_srv.listen_fd < 0; ai = ai->ai_next) {
        int fd = socket(ai->ai_family, ai->ai_socktype, ai->ai_protocol);
        if (fd < 0) {
            fail = errno;
            continue;
        }
        setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &on, sizeof on);
        if (bind(fd, ai->ai_addr, ai->ai_addrlen) == 0 && listen(fd, TT_HTTP_BACKLOG) == 0) tt_srv.listen_fd = fd;
        else fail = errno;
        if (tt_srv.listen_fd != fd) close(fd);
    }
    if (found) freeaddrinfo(found);
    if (tt_srv.listen_fd < 0) {
        snprintf(text, sizeof text, "%s", strerror(fail));
        for (char *p = text; *p; p++) *p = (char)tt_tolower((unsigned char)*p);
        tt_http_log("ERROR", "[Errno %d] error while attempting to bind on address ('%s', %d): %s", fail, tt_srv.host,
                    tt_srv.port, text);
        return false;
    }
    struct sockaddr_storage ss;
    socklen_t len = sizeof ss;
    tt_sock_nonblock(tt_srv.listen_fd);
    getsockname(tt_srv.listen_fd, (struct sockaddr *)&ss, &len);
    tt_http_bound_port = tt_sock_address(&ss, text, sizeof text);
    return true;
}

static void tt_http_hook_end(void) {
    tt_task *h = tt_srv.hook;
    if (h->drop) h->drop(h->frame);
    tt_srv.hook = NULL;
    tt_srv.hook_live = false;
}

static bool tt_http_begun(tt_task *self) {
    if (!tt_http_lifespan) return true;
    if (!tt_srv.hook_live) {
        tt_srv.hook = tt_http_lifespan();
        tt_srv.hook_live = true;
    }
    if (tt_srv.hook->poll(tt_srv.hook->frame, self)) {
        tt_http_hook_end();
        return true;
    }
    return tt_http_ready;
}

static bool tt_http_ended(tt_task *self) {
    tt_resumed = true;
    if (!tt_srv.hook_live) return true;
    if (!tt_srv.hook->poll(tt_srv.hook->frame, self)) return false;
    tt_http_hook_end();
    return true;
}

static bool tt_srv_start(tt_task *self) {
    if (!tt_http_begun(self)) return false;
    if (tt_http_lifespan && tt_unwinding) {
        tt_http_report_raised();
        tt_http_log("ERROR", "Application startup failed. Exiting.");
        tt_srv.status = 3;
        tt_srv.phase = TT_SP_END;
        return true;
    }
    tt_http_info("Application startup complete.");
    if (!tt_http_listen()) {
        tt_srv.status = 3;
        tt_srv.phase = TT_SP_STOP;
        return true;
    }
    tt_http_info(strchr(tt_srv.host, ':') ? "Uvicorn running on http://[%s]:%d (Press CTRL+C to quit)"
                                           : "Uvicorn running on http://%s:%d (Press CTRL+C to quit)",
                 tt_srv.host, tt_http_bound_port);
    tt_stop_soft = true;
    tt_srv.phase = TT_SP_RUN;
    return true;
}

static void tt_srv_nap(void) { tt_srv.nap = (tt_sleep){.due = tt_loop_now() + 100000000LL, .armed = false}; }

static bool tt_srv_run(tt_task *self) {
    if (tt_stop_wait(self)) {
        tt_http_info("Shutting down");
        close(tt_srv.listen_fd);
        tt_srv.listen_fd = -1;
        for (tt_hconn *c = tt_srv.active; c; c = c->next) tt_task_wake(&c->task);
        tt_sleep_cancel(&tt_srv.nap);
        tt_srv_nap();
        tt_srv.phase = TT_SP_DRAIN;
        return true;
    }
    int err = tt_http_accept_all(), ready = err ? -1 : tt_fd_tried(tt_srv.listen_fd, false, self, true);
    if (ready < 0) {
        long long failed = err ? tt_http_rarely(&tt_srv.unaccepted) : 0;
        if (failed) tt_http_log("WARNING", "accept() failed %lld time(s): [Errno %d] %s", failed, err, strerror(err));
        tt_srv_nap();
        tt_sleep_poll(&tt_srv.nap, self);
        return false;
    }
    return ready > 0;
}

static void tt_srv_hook_cancelled(tt_task *self) {
    bool paused = tt_srv.phase == TT_SP_RUN || tt_srv.phase == TT_SP_DRAIN;
    if (!paused || !self->cancelling || !tt_srv.hook_live) return;
    if (tt_srv.hook->poll(tt_srv.hook->frame, self)) tt_http_hook_end();
    if (!tt_ended_cancelled()) tt_http_report_raised();
}

static int tt_srv_cut(void) {
    int running = 0;
    tt_srv.cut = true;
    for (tt_hconn *c = tt_srv.active; c; c = c->next) {
        running += c->app != NULL;
        c->cut = true;
        tt_task_cancel(&c->task);
    }
    return running;
}

static bool tt_srv_drained(tt_task *self) {
    tt_sleep_cancel(&tt_srv.nap);
    if (tt_srv.forced) {
        self->cancelling = true;
        tt_srv_hook_cancelled(self);
        self->cancelling = false;
    }
    tt_stop_soft = tt_srv.forced;
    tt_srv.phase = TT_SP_STOP;
    return true;
}

static bool tt_srv_drain(tt_task *self) {
    if (tt_stop_count > 1 && !tt_srv.forced) {
        tt_srv.forced = true;
        tt_srv_cut();
    }
    if (tt_srv.live == 0) return tt_srv_drained(self);
    if (tt_srv.cut || !tt_sleep_poll(&tt_srv.nap, self)) return false;
    if (!tt_srv.drain_logged) {
        int64_t limit = tt_http_graceful < 0 ? TT_PAUSED : tt_loop_now() + tt_http_graceful * 1000000000LL;
        tt_http_info("Waiting for connections to close. (CTRL+C to force quit)");
        tt_srv.drain_logged = true;
        tt_srv.nap = (tt_sleep){.due = limit};
        if (!tt_sleep_poll(&tt_srv.nap, self)) return false;
    }
    int running = tt_srv_cut();
    tt_http_log("ERROR", "Cancel %d running task(s), timeout graceful shutdown exceeded", running);
    return false;
}

static bool tt_srv_stop(tt_task *self) {
    if (!tt_srv.shutdown_logged && !tt_srv.forced) tt_http_info("Waiting for application shutdown.");
    tt_srv.shutdown_logged = true;
    if (!tt_http_ended(self)) return false;
    if (tt_srv.forced) tt_ended_cancelled();
    else if (!tt_unwinding) tt_http_info("Application shutdown complete.");
    tt_http_report_raised();
    tt_http_info("Finished server process [%d]", (int)getpid());
    tt_srv.phase = TT_SP_END;
    return true;
}

static void tt_srv_drop(void *frame) {
    (void)frame;
    while (tt_srv.active) tt_task_cancel_now(&tt_srv.active->task);
    if (tt_srv.hook_live) tt_http_hook_end();
    if (tt_srv.listen_fd >= 0) close(tt_srv.listen_fd);
    tt_srv.listen_fd = -1;
}

static bool tt_srv_poll(void *frame, tt_task *self) {
    (void)frame;
    tt_srv_hook_cancelled(self);
    for (;;) {
        bool go = true;
        if (tt_srv.phase == TT_SP_START) go = tt_srv_start(self);
        else if (tt_srv.phase == TT_SP_RUN) go = tt_srv_run(self);
        else if (tt_srv.phase == TT_SP_STOP) go = tt_srv_stop(self);
        else if (tt_srv.phase == TT_SP_DRAIN) go = tt_srv_drain(self);
        else return true;
        if (!go) return false;
    }
}

static int tt_http_serve(const char *host, int port, tt_app app) {
    memset(&tt_srv, 0, sizeof tt_srv);
    tt_srv.app = app;
    tt_srv.host = host;
    tt_srv.port = port;
    tt_srv.listen_fd = -1;
    tt_srv.date_sec = -1;
    if (tt_http_max_held == 0) tt_http_max_held = tt_http_memory_share();
    tt_proxy_begin();
    tt_http_info("Started server process [%d]", (int)getpid());
    tt_http_info("Waiting for application startup.");
    tt_srv.task = (tt_task){.poll = tt_srv_poll, .drop = tt_srv_drop, .state = TT_TASK_READY};
    tt_loop_run(&tt_srv.task);
    tt_stop_soft = false;
    while (tt_srv.pool) {
        tt_hconn *next = tt_srv.pool->next;
        tt_free(tt_srv.pool);
        tt_srv.pool = next;
    }
    if (tt_http_sockets) tt_http_sockets->end();
    tt_proxy_end();
    tt_http_forget_logs();
    return tt_srv.status;
}
