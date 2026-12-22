enum { TT_SF_OPEN, TT_SF_PUT, TT_SF_END };

static tt_hconn *tt_web_conn(void *request) {
    tt_web_ctx *c = tt_web_of(request);
    return (tt_hconn *)((char *)c->response - offsetof(tt_hconn, resp));
}

static tt_Astream tt_web_stream_open(void *request, int line) {
    return (tt_Astream){.conn = tt_web_conn(request), .line = line, .kind = TT_SF_OPEN};
}

static tt_Astream tt_web_stream_put(void *request, tt_bytes *chunk, int line) {
    tt_hconn *c = tt_web_conn(request);
    bool whole = tt_stream_put(c, chunk->ptr, chunk->len);
    return (tt_Astream){.conn = c, .line = line, .kind = TT_SF_PUT, .failed = !whole};
}

static tt_Astream tt_web_stream_end(void *request, int line) {
    return (tt_Astream){.conn = tt_web_conn(request), .line = line, .kind = TT_SF_END};
}

static bool tt_web_is_gone(void *request, int line) {
    (void)line;
    tt_hconn *c = tt_web_conn(request);
    tt_stream_probe(c);
    return c->st.gone;
}

static bool tt_stream_poll_open(tt_Astream *f) {
    if (!tt_stream_head(f->conn)) tt_raise(TT_RUNTIME_ERROR, "The application sent an invalid response", f->line);
    return true;
}

static bool tt_stream_poll_end(tt_Astream *f) {
    if (!tt_stream_end(f->conn)) tt_raise(TT_RUNTIME_ERROR, "Too little data for declared Content-Length", f->line);
    return true;
}

static bool tt_stream_poll_put(tt_Astream *f, tt_task *task) {
    tt_hconn *c = f->conn;
    if (f->failed) {
        f->failed = false;
        tt_raise(TT_RUNTIME_ERROR, "Too much data for declared Content-Length", f->line);
        return true;
    }
    if (!f->started) {
        f->started = true;
        tt_task_wake(task);
        return false;
    }
    return tt_stream_unsent(c) <= TT_STREAM_HOLD;
}

static bool tt_poll_Astream(tt_Astream *f, tt_task *task) {
    if (f->kind == TT_SF_OPEN) return tt_stream_poll_open(f);
    if (f->kind == TT_SF_END) return tt_stream_poll_end(f);
    return tt_stream_poll_put(f, task);
}

static void tt_drop_Astream(tt_Astream *f) { (void)f; }
