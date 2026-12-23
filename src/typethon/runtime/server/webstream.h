enum { TT_SF_OPEN, TT_SF_PUT, TT_SF_END, TT_SF_RUN, TT_SF_SETTLE };
enum { TT_SF_FINE, TT_SF_MUCH, TT_SF_HEAD };

static tt_task *tt_web_inner_new(void *request);

static tt_hconn *tt_web_conn_of(tt_web_ctx *c) {
    return (tt_hconn *)((char *)c->response - offsetof(tt_hconn, resp));
}

static tt_hconn *tt_web_conn(void *request) { return tt_web_conn_of(tt_web_of(request)); }

static tt_Astream tt_web_future(void *request, int line, int kind) {
    return (tt_Astream){.conn = tt_web_conn(request), .request = request, .line = line, .kind = kind};
}

static tt_Astream tt_web_stream_open(void *request, int line) { return tt_web_future(request, line, TT_SF_OPEN); }

static tt_Astream tt_web_stream_end(void *request, int line) { return tt_web_future(request, line, TT_SF_END); }

static tt_Astream tt_web_run_inner(void *request, int line) { return tt_web_future(request, line, TT_SF_RUN); }

static tt_Astream tt_web_settled(void *request, int line) { return tt_web_future(request, line, TT_SF_SETTLE); }

static void tt_web_deliver(void *request, int line) {
    (void)line;
    tt_hconn *c = tt_web_conn(request);
    if (c->st.state == TT_ST_NONE) tt_stream_whole(c);
}

static bool tt_web_sent(void *request, int line) {
    (void)line;
    tt_web_ctx *w = tt_web_of(request);
    return w->inner != NULL ? w->released : tt_web_conn_of(w)->st.state != TT_ST_NONE;
}

static bool tt_web_waiting(void *request, int line) {
    (void)line;
    tt_web_ctx *w = tt_web_of(request);
    return w->wanted && !w->settled && !w->released;
}

static bool tt_web_ran(void *request, int line) {
    (void)line;
    return tt_web_of(request)->ran;
}

static bool tt_web_start(tt_web_ctx *w, tt_hconn *c) {
    w->zip->started = true;
    return tt_stream_head(c);
}

static bool tt_web_pass(tt_hconn *c, tt_text *out) {
    bool whole = out->len == 0 || tt_stream_put(c, out->ptr, (int64_t)out->len);
    tt_free(out->ptr);
    return whole;
}

static int tt_web_chunk(tt_web_ctx *w, tt_hconn *c, const char *p, int64_t n) {
    tt_deflate *z = w->zip;
    if (z == NULL) return tt_stream_put(c, p, n) ? TT_SF_FINE : TT_SF_MUCH;
    if (!z->started && !tt_web_start(w, c)) return TT_SF_HEAD;
    tt_text out = {0};
    z->feed(z, p, n, false, &out);
    return tt_web_pass(c, &out) ? TT_SF_FINE : TT_SF_MUCH;
}

static int tt_web_close(tt_web_ctx *w, tt_hconn *c) {
    tt_deflate *z = w->zip;
    tt_text out = {0};
    bool fresh = z != NULL && !z->started;
    if (fresh) z->empty(z, w->response, &out);
    if (z != NULL && !fresh) z->feed(z, "", 0, true, &out);
    if (fresh && !tt_web_start(w, c)) {
        tt_free(out.ptr);
        return TT_SF_HEAD;
    }
    bool whole = tt_web_pass(c, &out);
    bool ended = tt_stream_end(c);
    return ended && whole ? TT_SF_FINE : TT_SF_MUCH;
}

static tt_Astream tt_web_stream_put(void *request, tt_bytes *chunk, int line) {
    tt_Astream f = tt_web_future(request, line, TT_SF_PUT);
    f.failed = tt_web_chunk(tt_web_of(request), f.conn, chunk->ptr, chunk->len);
    return f;
}

static bool tt_web_is_gone(void *request, int line) {
    (void)line;
    tt_hconn *c = tt_web_conn(request);
    tt_stream_probe(c);
    return c->st.gone;
}

static void tt_web_inner_drop(tt_web_ctx *w) {
    tt_task *t = w->inner;
    w->inner = NULL;
    if (t != NULL && t->drop != NULL) t->drop(t->frame);
}

static bool tt_stream_poll_open(tt_Astream *f) {
    tt_web_ctx *w = tt_web_of(f->request);
    if (w->inner != NULL) {
        if (!w->released) w->wanted = true;
        return w->released;
    }
    if (!tt_stream_head(f->conn)) tt_raise(TT_RUNTIME_ERROR, "The application sent an invalid response", f->line);
    return true;
}

static bool tt_stream_poll_end(tt_Astream *f) {
    int bad = tt_web_close(tt_web_of(f->request), f->conn);
    if (bad == TT_SF_HEAD) tt_raise(TT_RUNTIME_ERROR, "The application sent an invalid response", f->line);
    if (bad == TT_SF_MUCH) tt_raise(TT_RUNTIME_ERROR, "Too little data for declared Content-Length", f->line);
    return true;
}

static bool tt_stream_poll_put(tt_Astream *f, tt_task *task) {
    tt_hconn *c = f->conn;
    if (f->failed != TT_SF_FINE) {
        bool head = f->failed == TT_SF_HEAD;
        f->failed = TT_SF_FINE;
        if (head) tt_raise(TT_RUNTIME_ERROR, "The application sent an invalid response", f->line);
        if (!head) tt_raise(TT_RUNTIME_ERROR, "Too much data for declared Content-Length", f->line);
        return true;
    }
    if (!f->started) {
        f->started = true;
        tt_task_wake(task);
        return false;
    }
    return tt_stream_unsent(c) <= TT_STREAM_HOLD;
}

static bool tt_stream_poll_settle(tt_Astream *f) {
    tt_web_ctx *w = tt_web_of(f->request);
    if (w->inner == NULL) tt_web_deliver(f->request, f->line);
    if (w->inner != NULL && !w->released) w->wanted = w->settled = true;
    return w->inner == NULL || w->released;
}

static bool tt_stream_poll_run(tt_Astream *f, tt_task *task) {
    tt_web_ctx *w = tt_web_of(f->request);
    if (!f->started) {
        f->started = true;
        tt_web_inner_drop(w);
        w->wanted = w->settled = w->released = w->live = false;
        w->inner = tt_web_inner_new(f->request);
        w->ran = true;
    }
    tt_task *t = w->inner;
    if (!t->poll(t->frame, task)) return w->wanted;
    tt_web_inner_drop(w);
    return true;
}

static bool tt_web_release(tt_web_ctx *w) {
    w->released = true;
    if (w->settled) tt_stream_whole(tt_web_conn_of(w));
    if (w->settled) return true;
    return w->zip != NULL || tt_stream_head(tt_web_conn_of(w));
}

static bool tt_web_follow(tt_web_ctx *w, tt_task *task) {
    if (w->inner == NULL) return true;
    bool kept = !tt_unwinding && (w->live || w->settled) && w->wanted && !w->released;
    if (!w->released && !(kept && tt_web_release(w))) {
        tt_web_inner_drop(w);
        return true;
    }
    tt_task *t = w->inner;
    if (!t->poll(t->frame, task)) return false;
    tt_web_inner_drop(w);
    return true;
}

static bool tt_poll_Astream(tt_Astream *f, tt_task *task) {
    if (f->kind == TT_SF_OPEN) return tt_stream_poll_open(f);
    if (f->kind == TT_SF_END) return tt_stream_poll_end(f);
    if (f->kind == TT_SF_RUN) return tt_stream_poll_run(f, task);
    if (f->kind == TT_SF_SETTLE) return tt_stream_poll_settle(f);
    return tt_stream_poll_put(f, task);
}

static void tt_drop_Astream(tt_Astream *f) { (void)f; }
