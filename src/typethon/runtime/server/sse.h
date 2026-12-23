static void tt_web_send_ping(void *owner, tt_hconn *c) { tt_web_chunk(owner, c, ": ping\n\n", 8); }

static void tt_web_stream_ping(void *request, int64_t ms, int line) {
    (void)line;
    tt_hconn *c = tt_web_conn(request);
    c->st.ping_every = ms * 1000000;
    c->st.last = tt_loop_now();
    c->st.owner = tt_web_of(request);
    c->st.send_ping = tt_web_send_ping;
}
