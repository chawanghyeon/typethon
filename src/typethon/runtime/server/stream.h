static void tt_stream_drop_out(tt_hconn *c) {
    c->st.gone = true;
    c->out.len = 0;
    c->out_pos = 0;
}

static void tt_stream_flush(tt_hconn *c) {
    while (!c->st.gone && c->out_pos < (int64_t)c->out.len) {
        int pushed = tt_conn_push(c);
        if (pushed > 0) tt_conn_stall(c);
        if (pushed < 0) tt_stream_drop_out(c);
        if (pushed <= 0) break;
    }
    tt_conn_settle(c);
}

static int64_t tt_stream_unsent(tt_hconn *c) { return c->st.gone ? 0 : (int64_t)c->out.len - c->out_pos; }

static void tt_stream_probe(tt_hconn *c) {
    if (c->st.state != TT_ST_OPEN) return;
    tt_stream_flush(c);
    while (!c->st.gone && c->in_len - c->in_pos < TT_STREAM_HOLD) {
        int64_t n = tt_http_fill(c);
        if (n > 0) continue;
        if (n != -1) tt_stream_drop_out(c);
        break;
    }
}

static void tt_stream_keepalive(tt_hconn *c, tt_task *self) {
    tt_stream *s = &c->st;
    if (s->ping_every <= 0 || s->state != TT_ST_OPEN || s->gone) return;
    if (tt_loop_now() >= s->last + s->ping_every) {
        s->send_ping(s->owner, c);
        s->last = tt_loop_now();
    }
    int64_t due = s->last + s->ping_every;
    if (!s->ping_on || s->ping_due != due) {
        tt_sleep_cancel(&s->ping);
        s->ping = (tt_sleep){.due = due};
        s->ping_due = due;
        s->ping_on = true;
    }
    tt_sleep_poll(&s->ping, self);
}

static int tt_stream_wait(tt_hconn *c, tt_task *self) {
    bool full = tt_stream_unsent(c) > TT_STREAM_HOLD;
    tt_stream_probe(c);
    if (full && tt_stream_unsent(c) <= TT_STREAM_HOLD) tt_task_wake(self);
    if (!c->st.gone && c->in_len - c->in_pos < TT_STREAM_HOLD) tt_fd_tried(c->fd, false, self, false);
    if (!c->st.gone && tt_stream_unsent(c) > 0 && tt_conn_wait(c, self, true) == TT_CONN_END) tt_stream_drop_out(c);
    tt_stream_keepalive(c, self);
    if (c->st.gone && !c->st.cancel_set) tt_task_wake(self);
    return TT_CONN_WAIT;
}

static int tt_stream_finish(tt_hconn *c, bool raised) {
    tt_stream *s = &c->st;
    tt_fd_cancel(c->fd, false, &c->task);
    tt_sleep_cancel(&s->ping);
    s->ping_on = false;
    if (s->gone) return TT_CONN_END;
    if (!raised && s->state != TT_ST_DONE) tt_http_log("ERROR", "ASGI callable returned without completing response.");
    if (raised || s->state != TT_ST_DONE) c->keep = false;
    c->phase = TT_PH_WRITE;
    tt_conn_stall(c);
    return TT_CONN_STEP;
}

static bool tt_stream_head(tt_hconn *c) {
    c->out.len = 0;
    c->out_pos = 0;
    if (!tt_http_reply_head(c)) {
        c->out.len = 0;
        return false;
    }
    c->st.state = TT_ST_OPEN;
    c->st.last = tt_loop_now();
    tt_http_access(c, c->resp.status);
    tt_stream_flush(c);
    return true;
}

static bool tt_stream_put(tt_hconn *c, const char *p, int64_t n) {
    if (c->st.gone) return true;
    if (tt_stream_unsent(c) == 0) tt_conn_stall(c);
    if (!tt_http_reply_body(c, p, n)) return false;
    c->st.last = tt_loop_now();
    tt_stream_flush(c);
    return true;
}

static bool tt_stream_end(tt_hconn *c) {
    bool whole = true;
    if (!c->st.gone) {
        whole = tt_http_reply_end(c);
        tt_stream_flush(c);
    }
    c->st.state = TT_ST_DONE;
    return whole;
}

static void tt_stream_whole(tt_hconn *c) {
    tt_http_answer(c, false);
    c->out_pos = 0;
    c->st.state = TT_ST_DONE;
    tt_conn_stall(c);
    tt_stream_flush(c);
}
