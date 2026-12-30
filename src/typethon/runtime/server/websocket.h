#define TT_WS_GUID "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
#define TT_WS_LIMIT ((int64_t)16777216)
#define TT_WS_BACKLOG ((int64_t)67108864)
#define TT_WS_PING_NS 20000000000LL
#define TT_WS_CLOSE_NS 10000000000LL

enum { TT_WSK_NONE, TT_WSK_TEXT, TT_WSK_BYTES, TT_WSK_LOST };
enum { TT_WSA_NEW, TT_WSA_OPEN, TT_WSA_CLOSED };
enum { TT_WSO_CONT = 0, TT_WSO_TEXT = 1, TT_WSO_BINARY = 2, TT_WSO_CLOSE = 8, TT_WSO_PING = 9, TT_WSO_PONG = 10 };
enum { TT_WSP_NEED, TT_WSP_OK, TT_WSP_FAIL };

struct tt_ws {
    tt_hconn *conn;
    int64_t handle, code;
    void *ctx;
    int app, kind, frag_op;
    bool started, failed, stopped, opened, rejected, close_sent, finished, left, gone, dead, eof, lost_taken, ping_out;
    bool frag_open, shut;
    tt_str msg, reason;
    tt_text frag, extra;
    tt_Awebsocket *first, *last;
    tt_task *task;
    int64_t ping_due, pong_due, close_due, timer_due;
    uint32_t ping_seq;
    unsigned char ping_data[4];
    char accept[28];
    tt_sleep timer;
};

typedef struct {
    int op;
    bool fin;
    int64_t len, head;
    unsigned char mask[4];
} tt_ws_head;

typedef struct {
    tt_ws *ws;
    uint32_t gen;
} tt_ws_slot;

static tt_ws_slot *tt_ws_slots;
static int64_t tt_ws_slot_count;
static int64_t tt_ws_slot_cap;
static const char tt_ws_digits[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

static bool tt_ws_key_valid(const tt_str *key) {
    if (key->len != 24 || key->ptr[22] != '=' || key->ptr[23] != '=') return false;
    for (int i = 0; i < 22; i++) {
        if (key->ptr[i] == 0 || strchr(tt_ws_digits, key->ptr[i]) == NULL) return false;
    }
    return true;
}

static tt_bytes tt_digest_hash(tt_str *name, tt_bytes *data, int line);
static tt_bytes tt_digest_b64_encode(tt_bytes *s, tt_bytes *alt, int line);

static void tt_ws_accept_key(const tt_str *key, char *out) {
    char joined[60];
    memcpy(joined, key->ptr, 24);
    memcpy(joined + 24, TT_WS_GUID, 36);
    tt_str sha1 = tt_str_view("sha1", 4), alt = tt_str_view("+/", 2);
    tt_bytes data = tt_bytes_new(joined, sizeof joined), digest = tt_digest_hash(&sha1, &data, 0);
    tt_bytes text = tt_digest_b64_encode(&digest, &alt, 0);
    memcpy(out, text.ptr, 28);
    tt_drop_bytes(&data);
    tt_drop_bytes(&digest);
    tt_drop_bytes(&text);
}

static void tt_ws_rest(tt_ws *ws) { ws->ping_due = tt_loop_now() + TT_WS_PING_NS; }

static tt_ws *tt_ws_get(int64_t handle) {
    int64_t at = (handle & 0xFFFFFFFFLL) - 1;
    if (at < 0 || at >= tt_ws_slot_count) return NULL;
    tt_ws_slot *slot = &tt_ws_slots[at];
    return slot->ws != NULL && slot->gen == (uint32_t)((uint64_t)handle >> 32) ? slot->ws : NULL;
}

static tt_ws *tt_ws_new(tt_hconn *c) {
    int64_t at = 0;
    while (at < tt_ws_slot_count && tt_ws_slots[at].ws != NULL) at++;
    if (at == tt_ws_slot_count) {
        if (at == tt_ws_slot_cap) {
            tt_ws_slot_cap = tt_grown(tt_ws_slot_cap, at + 1, 16);
            tt_ws_slots = tt_realloc(tt_ws_slots, (size_t)tt_size(0, tt_ws_slot_cap, (int64_t)sizeof(tt_ws_slot)));
        }
        tt_ws_slots[at] = (tt_ws_slot){0};
        tt_ws_slot_count++;
    }
    tt_ws *ws = tt_alloc(sizeof(tt_ws));
    memset(ws, 0, sizeof(tt_ws));
    tt_ws_slots[at].ws = ws;
    tt_ws_slots[at].gen++;
    ws->handle = (int64_t)(((uint64_t)tt_ws_slots[at].gen << 32) | (uint64_t)(at + 1));
    ws->conn = c;
    ws->msg = ws->reason = tt_no_str();
    return ws;
}

static void tt_ws_wake(tt_ws *ws) {
    if (ws->first != NULL) tt_task_wake(ws->first->task);
}

static void tt_ws_enqueue(tt_ws *ws, tt_Awebsocket *f, tt_task *task) {
    if (f->task == NULL) {
        f->prev = ws->last;
        if (ws->last != NULL) ws->last->next = f;
        else ws->first = f;
        ws->last = f;
    }
    f->task = task;
}

static void tt_ws_dequeue(tt_ws *ws, tt_Awebsocket *f) {
    if (f->task == NULL) return;
    if (f->prev != NULL) f->prev->next = f->next;
    else ws->first = f->next;
    if (f->next != NULL) f->next->prev = f->prev;
    else ws->last = f->prev;
    f->prev = f->next = NULL;
    f->task = NULL;
}

static void tt_ws_attend(tt_ws *ws) {
    if (ws->task != NULL && ws->task != tt_current) tt_task_wake(ws->task);
}

static void tt_ws_gone(tt_ws *ws, int64_t code, const char *why, size_t n) {
    if (ws->gone) return;
    ws->gone = true;
    ws->code = code;
    ws->reason = tt_str_new(why, (int64_t)n);
    tt_ws_wake(ws);
}

static bool tt_ws_ready(tt_ws *ws) {
    if (ws->kind == TT_WSK_NONE && ws->gone) ws->kind = TT_WSK_LOST;
    return ws->kind != TT_WSK_NONE;
}

static void tt_ws_next(tt_ws *ws) {
    if (ws->first == NULL) return;
    if (tt_ws_ready(ws)) tt_ws_wake(ws);
    else tt_ws_attend(ws);
}

static void tt_ws_drain(tt_hconn *c, tt_ws *ws) {
    int pushed = 1;
    while (pushed > 0 && c->out_pos < (int64_t)c->out.len) pushed = tt_conn_push(c);
    if (pushed < 0) ws->dead = true;
    tt_conn_settle(c);
    if ((int64_t)c->out.len - c->out_pos > TT_WS_BACKLOG) ws->dead = true;
    if (!ws->dead) return;
    c->out.len = (size_t)(c->out_pos = 0);
    tt_ws_gone(ws, 1006, "", 0);
}

static void tt_ws_send_frame(tt_hconn *c, tt_ws *ws, int op, const unsigned char *d, int64_t n) {
    unsigned char head[10];
    size_t size = 2;
    head[0] = (unsigned char)(0x80 | op);
    if (n < 126) {
        head[1] = (unsigned char)n;
    } else if (n < 65536) {
        head[1] = 126;
        head[2] = (unsigned char)(n >> 8);
        head[3] = (unsigned char)(n & 255);
        size = 4;
    } else {
        head[1] = 127;
        for (int i = 0; i < 8; i++) head[2 + i] = (unsigned char)(n >> (56 - 8 * i));
        size = 10;
    }
    tt_text_put(&c->out, (const char *)head, size);
    tt_text_put(&c->out, (const char *)d, (size_t)n);
    if (op == TT_WSO_CLOSE) {
        ws->close_sent = true;
        ws->close_due = tt_loop_now() + TT_WS_CLOSE_NS;
    }
    tt_ws_drain(c, ws);
    if (ws->close_sent || ws->dead || c->out_pos < (int64_t)c->out.len) tt_ws_attend(ws);
}

static void tt_ws_close_frame(tt_ws *ws, int64_t code, const char *why, size_t n) {
    unsigned char body[125];
    if (ws->close_sent || ws->dead) return;
    body[0] = (unsigned char)(code >> 8);
    body[1] = (unsigned char)(code & 255);
    memcpy(body + 2, why, n);
    tt_ws_send_frame(ws->conn, ws, TT_WSO_CLOSE, body, (int64_t)n + 2);
}

static int tt_ws_fail_n(tt_ws *ws, int64_t code, const char *why, size_t n) {
    size_t kept = n > 123 ? 123 : n;
    tt_ws_close_frame(ws, code, why, kept);
    ws->finished = true;
    tt_ws_gone(ws, code, why, kept);
    return TT_WSP_FAIL;
}

static int tt_ws_fail(tt_ws *ws, int64_t code, const char *why) { return tt_ws_fail_n(ws, code, why, strlen(why)); }

static bool tt_ws_decode(tt_ws *ws, const unsigned char *d, int64_t n, tt_str *out) {
    int64_t at = 0, end = 0;
    const char *why = "";
    char text[96];
    while (at < n && tt_utf8_step(d, n, at, &end, &why)) at = end;
    if (at < n) {
        snprintf(text, sizeof text, "%s at position %lld", why, (long long)at);
        tt_ws_fail(ws, 1007, text);
        return false;
    }
    *out = tt_str_new((const char *)d, n);
    return true;
}

static bool tt_ws_code_valid(int64_t code) {
    return (code >= 1000 && code <= 1003) || (code >= 1007 && code <= 1014) || (code >= 3000 && code < 5000);
}

static int tt_ws_head_read(tt_ws *ws, const unsigned char *p, int64_t avail, tt_ws_head *h) {
    int64_t n, at = 2;
    if (avail < 2) return TT_WSP_NEED;
    h->op = p[0] & 0x0F;
    h->fin = (p[0] & 0x80) != 0;
    n = p[1] & 0x7F;
    if ((p[0] & 0x70) != 0) return tt_ws_fail(ws, 1002, "reserved bits must be 0");
    if ((h->op > 2 && h->op < 8) || h->op > 10) return tt_ws_fail(ws, 1002, "invalid opcode");
    if ((p[1] & 0x80) == 0) return tt_ws_fail(ws, 1002, "incorrect masking");
    if (h->op >= 8 && !h->fin) return tt_ws_fail(ws, 1002, "fragmented control frame");
    if (h->op >= 8 && n > 125) return tt_ws_fail(ws, 1002, "control frame too long");
    if (n >= 126) {
        int64_t width = n == 126 ? 2 : 8;
        if (avail < 2 + width) return TT_WSP_NEED;
        uint64_t wide = 0;
        for (int64_t i = 0; i < width; i++) wide = wide << 8 | p[2 + i];
        n = wide > (uint64_t)INT64_MAX ? INT64_MAX : (int64_t)wide;
        at += width;
    }
    if (h->op < 8 && n > TT_WS_LIMIT - (int64_t)ws->frag.len) {
        char why[96];
        snprintf(why, sizeof why, "over size limit (%lld > %lld bytes)", (long long)n,
                 (long long)(TT_WS_LIMIT - (int64_t)ws->frag.len));
        return tt_ws_fail(ws, 1009, why);
    }
    if (avail < at + 4) return TT_WSP_NEED;
    memcpy(h->mask, p + at, 4);
    h->len = n;
    h->head = at + 4;
    return TT_WSP_OK;
}

static int tt_ws_closing(tt_hconn *c, tt_ws *ws, const unsigned char *d, int64_t n) {
    int64_t code = 1005;
    tt_str reason = tt_no_str();
    if (n == 1) return tt_ws_fail(ws, 1002, "close frame too short");
    if (n >= 2) {
        code = (int64_t)d[0] << 8 | d[1];
        if (!tt_ws_code_valid(code)) return tt_ws_fail(ws, 1002, "invalid status code");
        if (!tt_ws_decode(ws, d + 2, n - 2, &reason)) return TT_WSP_FAIL;
    }
    ws->finished = true;
    ws->left = !ws->close_sent;
    if (!ws->close_sent) tt_ws_send_frame(c, ws, TT_WSO_CLOSE, d, n);
    tt_ws_gone(ws, code, reason.ptr, (size_t)reason.len);
    tt_drop_str(&reason);
    return TT_WSP_OK;
}

static int tt_ws_control(tt_hconn *c, tt_ws *ws, int op, const unsigned char *d, int64_t n) {
    if (op == TT_WSO_PING) {
        if (!ws->close_sent) tt_ws_send_frame(c, ws, TT_WSO_PONG, d, n);
    } else if (op == TT_WSO_PONG) {
        if (ws->ping_out && n == 4 && memcmp(d, ws->ping_data, 4) == 0) {
            ws->ping_out = false;
            tt_ws_rest(ws);
        }
    } else {
        return tt_ws_closing(c, ws, d, n);
    }
    return TT_WSP_OK;
}

static int tt_ws_complete(tt_ws *ws) {
    tt_str msg = tt_no_str();
    bool text = ws->frag_op == TT_WSO_TEXT, ok = true;
    if (ws->close_sent) {
        ws->frag.len = 0;
        ws->frag_open = false;
        return TT_WSP_OK;
    }
    if (text) ok = tt_ws_decode(ws, (const unsigned char *)ws->frag.ptr, (int64_t)ws->frag.len, &msg);
    else msg = tt_bytes_new(ws->frag.ptr, (int64_t)ws->frag.len);
    ws->frag.len = 0;
    ws->frag_open = false;
    if (ws->frag.cap > ((size_t)1 << 20)) {
        tt_free(ws->frag.ptr);
        ws->frag = (tt_text){0};
    }
    if (!ok) return TT_WSP_FAIL;
    tt_drop_bytes(&ws->msg);
    ws->msg = msg;
    ws->kind = text ? TT_WSK_TEXT : TT_WSK_BYTES;
    tt_ws_wake(ws);
    return TT_WSP_OK;
}

static int tt_ws_data(tt_ws *ws, const tt_ws_head *h, const unsigned char *d) {
    if (h->op == TT_WSO_CONT && !ws->frag_open) return tt_ws_fail(ws, 1002, "unexpected continuation data");
    if (h->op != TT_WSO_CONT && ws->frag_open) return tt_ws_fail(ws, 1002, "expected a continuation frame");
    if (h->op != TT_WSO_CONT) ws->frag_op = h->op;
    ws->frag_open = true;
    tt_text_put(&ws->frag, (const char *)d, (size_t)h->len);
    return h->fin ? tt_ws_complete(ws) : TT_WSP_OK;
}

static int tt_ws_frame(tt_hconn *c, tt_ws *ws) {
    int64_t avail = c->in_len - c->in_pos;
    if (avail < 2) return TT_WSP_NEED;
    unsigned char *p = (unsigned char *)c->in + c->in_pos, *data;
    tt_ws_head h = {0};
    int state = tt_ws_head_read(ws, p, avail, &h);
    if (state != TT_WSP_OK) return state;
    if (avail < h.head + h.len) return TT_WSP_NEED;
    data = p + h.head;
    for (int64_t i = 0; i < h.len; i++) data[i] ^= h.mask[i & 3];
    c->in_pos += h.head + h.len;
    c->spent += TT_HTTP_COST;
    return h.op >= 8 ? tt_ws_control(c, ws, h.op, data, h.len) : tt_ws_data(ws, &h, data);
}

static bool tt_ws_reading(tt_ws *ws) {
    if (ws->dead || ws->eof || ws->rejected || ws->finished || ws->app == TT_WSA_NEW) return false;
    return ws->close_sent || (ws->kind == TT_WSK_NONE && !ws->gone);
}

static void tt_ws_pump(tt_hconn *c) {
    tt_ws *ws = c->ws;
    while (tt_ws_reading(ws)) {
        if (tt_conn_spent(c)) break;
        int state = tt_ws_frame(c, ws);
        if (state == TT_WSP_OK) continue;
        if (state == TT_WSP_FAIL) break;
        int64_t got = tt_http_fill(c);
        if (got > 0) continue;
        if (got == -1) break;
        ws->eof = true;
        tt_ws_gone(ws, got == 0 ? 1005 : 1006, "", 0);
    }
}

static void tt_ws_shut(tt_hconn *c, tt_ws *ws) {
    bool over = ws->finished || ws->dead || ws->eof || ws->rejected;
    if (ws->shut || !over || c->out_pos < (int64_t)c->out.len) return;
    ws->shut = true;
    shutdown(c->fd, SHUT_WR);
}

static void tt_ws_access(tt_hconn *c, const char *tail) {
    tt_request *r = &c->req;
    tt_text entry = {0};
    if (!tt_http_access_log) return;
    tt_http_prefix(&entry, "INFO", 1);
    tt_http_client(&entry, r);
    tt_http_put(&entry, "WebSocket ");
    tt_url_quote(r->path.ptr, r->path.len, "/", &entry);
    if (r->query.len > 0) {
        tt_http_put(&entry, "?");
        tt_text_put(&entry, r->query.ptr, (size_t)r->query.len);
    }
    tt_http_putf(&entry, "\" %s\n", tail);
    tt_http_emit(1, &entry);
}

static void tt_ws_told(tt_hconn *c, int status) {
    char tail[16];
    c->keep = false;
    snprintf(tail, sizeof tail, "%d", status);
    tt_ws_access(c, tail);
}

static void tt_ws_answer(tt_hconn *c, int status, const char *text, const tt_str *url) {
    tt_text *o = &c->out;
    tt_http_putf(o, "HTTP/1.1 %d %s\r\nDate: ", status, tt_http_phrase(status));
    tt_http_put(o, tt_http_date());
    tt_http_putf(o, "\r\nConnection: close\r\nContent-Length: %zu\r\n", strlen(text));
    if (url != NULL && url->len > 0) {
        tt_http_put(o, "location: ");
        tt_text_put(o, url->ptr, (size_t)url->len);
        tt_http_put(o, "\r\n");
    }
    tt_http_put(o, "Content-Type: text/plain; charset=utf-8\r\n\r\n");
    tt_http_put(o, text);
    tt_ws_told(c, status);
}

static void tt_ws_refused(tt_ws *ws) {
    ws->rejected = true;
    ws->app = TT_WSA_CLOSED;
    tt_ws_gone(ws, 1006, "", 0);
}

static void tt_ws_reject(tt_hconn *c, tt_ws *ws, int status, const char *text, const tt_str *url) {
    tt_ws_answer(c, status, text, url);
    tt_ws_refused(ws);
}

static int tt_ws_find(tt_request *r, const char *name, tt_str *value) {
    int found = 0;
    for (int64_t i = r->header_count; i-- > 0;) {
        tt_header *h = &r->headers[i];
        if (!tt_http_ieq(h->name.ptr, h->name.len, name)) continue;
        *value = h->value;
        found++;
    }
    return found;
}

static bool tt_ws_last(tt_request *r, const char *name, tt_str *value) {
    for (int64_t i = r->header_count - 1; i >= 0; i--) {
        if (!tt_http_ieq(r->headers[i].name.ptr, r->headers[i].name.len, name)) continue;
        *value = r->headers[i].value;
        return true;
    }
    return false;
}

static bool tt_ws_requested(tt_request *r) {
    tt_str connection = tt_no_str(), upgrade = tt_no_str();
    if (!tt_ws_last(r, "connection", &connection) || !tt_ws_last(r, "upgrade", &upgrade)) return false;
    return tt_http_has_token(connection.ptr, connection.len, "upgrade") && tt_http_ieq(upgrade.ptr, upgrade.len, "websocket");
}

static bool tt_ws_header_ok(tt_request *r, const char *name, const char *label, tt_str *value, char *msg) {
    int count = tt_ws_find(r, name, value);
    if (count == 1 && value->len > 0) return true;
    if (count == 0) snprintf(msg, 300, "missing %s header", label);
    else if (count > 1) snprintf(msg, 300, "invalid %s header: multiple values", label);
    else snprintf(msg, 300, "empty %s header", label);
    return false;
}

static bool tt_ws_check(tt_hconn *c, tt_str *key, char *msg) {
    tt_request *r = &c->req;
    tt_str version = tt_no_str();
    if (r->method.len != 3 || memcmp(r->method.ptr, "GET", 3) != 0) {
        snprintf(msg, 300, "invalid request");
        return false;
    }
    if (!tt_ws_header_ok(r, "sec-websocket-key", "Sec-WebSocket-Key", key, msg)) return false;
    if (!tt_ws_key_valid(key)) {
        snprintf(msg, 300, "invalid Sec-WebSocket-Key header: %.*s", (int)(key->len > 100 ? 100 : key->len), key->ptr);
        return false;
    }
    if (!tt_ws_header_ok(r, "sec-websocket-version", "Sec-WebSocket-Version", &version, msg)) return false;
    if (version.len != 2 || memcmp(version.ptr, "13", 2) != 0) {
        snprintf(msg, 300, "invalid Sec-WebSocket-Version header: %.*s", (int)(version.len > 100 ? 100 : version.len),
                 version.ptr);
        return false;
    }
    return true;
}

static bool tt_ws_upgrade(tt_hconn *c) {
    char msg[300], text[360];
    tt_str key = tt_no_str();
    if (!tt_ws_requested(&c->req)) return false;
    if (!tt_ws_check(c, &key, msg)) {
        snprintf(text, sizeof text, "Failed to open a WebSocket connection: %s.\n", msg);
        tt_ws_answer(c, 400, text, NULL);
        c->phase = TT_PH_WRITE;
        c->out_pos = 0;
        tt_conn_stall(c);
        return true;
    }
    c->ws = tt_ws_new(c);
    c->req.ws = c->ws;
    tt_ws_accept_key(&key, c->ws->accept);
    c->phase = TT_PH_SOCKET;
    c->app_live = false;
    return true;
}

static void tt_ws_start(tt_hconn *c, tt_ws *ws) {
    tt_conn_begin(c);
    ws->started = true;
}

static void tt_ws_stop(tt_hconn *c, tt_ws *ws) {
    ws->stopped = true;
    if (c->app != NULL && ws->app == TT_WSA_OPEN && !ws->close_sent) {
        tt_ws_close_frame(ws, 1012, "", 0);
        tt_ws_gone(ws, 1012, "", 0);
    }
    ws->finished = ws->finished || ws->close_sent;
}

static void tt_ws_keepalive(tt_hconn *c, tt_ws *ws, int64_t now) {
    unsigned char data[4];
    if (ws->ping_out && now >= ws->pong_due) {
        tt_ws_fail(ws, 1011, "keepalive ping timeout");
        return;
    }
    if (ws->ping_out || now < ws->ping_due) return;
    for (int i = 0; i < 4; i++) data[i] = (unsigned char)(ws->ping_seq >> (24 - 8 * i));
    ws->ping_seq++;
    memcpy(ws->ping_data, data, 4);
    ws->ping_out = true;
    ws->pong_due = now + TT_WS_PING_NS;
    tt_ws_send_frame(c, ws, TT_WSO_PING, data, 4);
}

static void tt_ws_clock(tt_hconn *c, tt_ws *ws) {
    int64_t now = tt_loop_now();
    if (!ws->stopped && tt_loop_stopping()) tt_ws_stop(c, ws);
    if (ws->close_sent && now >= ws->close_due && !ws->dead) {
        ws->dead = true;
        tt_ws_gone(ws, 1006, "", 0);
    }
    if (ws->app == TT_WSA_OPEN && !ws->close_sent && !ws->gone) tt_ws_keepalive(c, ws, now);
}

static void tt_ws_over(tt_hconn *c, tt_ws *ws) {
    tt_task *t = c->app;
    tt_http_report_raised();
    if (t->drop != NULL) t->drop(t->frame);
    c->app = NULL;
    ws->ctx = NULL;
    if (ws->app == TT_WSA_NEW) {
        if (!ws->failed) tt_http_log("ERROR", "ASGI callable returned without completing handshake.");
        tt_ws_reject(c, ws, 500, "Internal Server Error", NULL);
    }
    tt_ws_gone(ws, 1006, "", 0);
}

static bool tt_ws_done(tt_hconn *c, tt_ws *ws) {
    if (ws->dead) return true;
    if (c->out_pos < (int64_t)c->out.len) return false;
    if (!ws->close_sent || ws->finished || ws->eof) return true;
    return tt_loop_now() >= ws->close_due;
}

static void tt_ws_free(tt_ws *ws) {
    int64_t at = (ws->handle & 0xFFFFFFFFLL) - 1;
    tt_sleep_cancel(&ws->timer);
    while (ws->first != NULL) {
        tt_ws_wake(ws);
        tt_ws_dequeue(ws, ws->first);
    }
    tt_drop_bytes(&ws->msg);
    tt_drop_str(&ws->reason);
    tt_free(ws->frag.ptr);
    tt_free(ws->extra.ptr);
    tt_ws_slots[at].ws = NULL;
    tt_free(ws);
}

static int tt_ws_end(tt_hconn *c, tt_ws *ws) {
    if (ws->opened) tt_http_info("connection closed");
    c->req.ws = NULL;
    c->ws = NULL;
    tt_ws_free(ws);
    c->keep = false;
    return tt_conn_next(c);
}

static void tt_ws_arm(tt_ws *ws, tt_task *self) {
    int64_t due = 0;
    if (ws->close_sent) due = ws->close_due;
    else if (ws->app == TT_WSA_OPEN && !ws->gone) due = ws->ping_out ? ws->pong_due : ws->ping_due;
    if (due == 0) return;
    if (due != ws->timer_due) {
        tt_sleep_cancel(&ws->timer);
        ws->timer = (tt_sleep){.due = due};
        ws->timer_due = due;
    }
    tt_sleep_poll(&ws->timer, self);
}

static int tt_ws_block(tt_hconn *c, tt_ws *ws, tt_task *self) {
    tt_conn_slim(c);
    bool pending = c->out_pos < (int64_t)c->out.len;
    int tried = pending && !ws->dead ? tt_fd_tried(c->fd, true, self, true) : 0;
    if (tried == 0 && tt_ws_reading(ws)) tried = tt_fd_tried(c->fd, false, self, true);
    if (tried < 0) {
        ws->dead = true;
        tt_ws_gone(ws, 1006, "", 0);
    }
    if (tried != 0) return TT_CONN_STEP;
    tt_ws_arm(ws, self);
    return TT_CONN_WAIT;
}

static int tt_ws_poll(tt_hconn *c, tt_task *self) {
    tt_ws *ws = c->ws;
    ws->task = self;
    if (!ws->started) tt_ws_start(c, ws);
    tt_ws_clock(c, ws);
    tt_ws_pump(c);
    if (c->app != NULL) {
        tt_task *t = c->app;
        if (t->poll(t->frame, self)) tt_ws_over(c, ws);
        tt_ws_pump(c);
    }
    tt_ws_drain(c, ws);
    if (c->app == NULL && tt_ws_done(c, ws)) return tt_ws_end(c, ws);
    tt_ws_shut(c, ws);
    return tt_ws_block(c, ws, self);
}

static void tt_ws_release(tt_hconn *c) {
    if (c->ws == NULL) return;
    c->req.ws = NULL;
    tt_ws_free(c->ws);
    c->ws = NULL;
}

static void tt_ws_free_all(void) {
    for (int64_t i = 0; i < tt_ws_slot_count; i++) {
        if (tt_ws_slots[i].ws != NULL) tt_ws_free(tt_ws_slots[i].ws);
    }
    tt_free(tt_ws_slots);
    tt_ws_slots = NULL;
    tt_ws_slot_count = tt_ws_slot_cap = 0;
}

static bool tt_poll_Awebsocket(tt_Awebsocket *f, tt_task *task) {
    tt_ws *ws = tt_ws_get(f->handle);
    if (ws == NULL) return true;
    tt_ws_pump(ws->conn);
    if (tt_ws_ready(ws)) {
        tt_ws_dequeue(ws, f);
        return true;
    }
    tt_ws_enqueue(ws, f, task);
    tt_ws_attend(ws);
    return false;
}

static void tt_drop_Awebsocket(tt_Awebsocket *f) {
    tt_ws *ws = tt_ws_get(f->handle);
    if (ws == NULL || f->task == NULL) return;
    tt_ws_dequeue(ws, f);
    tt_ws_next(ws);
}

static int64_t tt_web_ws_open(void *request, int line) {
    (void)line;
    tt_web_ctx *c = tt_web_of(request);
    c->request->ws->ctx = c;
    return c->request->ws->handle;
}

static bool tt_web_ws_is(void *request, int line) {
    (void)line;
    return tt_web_of(request)->request->ws != NULL;
}

static int64_t tt_web_ws_ctx(int64_t handle, int line) {
    tt_ws *ws = tt_ws_get(handle);
    if (ws == NULL || ws->ctx == NULL) {
        tt_raise(TT_RUNTIME_ERROR, "the websocket belongs to a connection that has ended", line);
        return 0;
    }
    return (int64_t)(intptr_t)ws->ctx;
}

static int64_t tt_web_ws_state(int64_t handle, int line) {
    (void)line;
    tt_ws *ws = tt_ws_get(handle);
    return ws == NULL ? TT_WSA_CLOSED : ws->app;
}

static bool tt_web_ws_ended(int64_t handle, int line) {
    (void)line;
    tt_ws *ws = tt_ws_get(handle);
    return ws == NULL || ws->lost_taken;
}

static tt_Awebsocket tt_web_ws_wait(int64_t handle, int line) {
    (void)line;
    return (tt_Awebsocket){.handle = handle};
}

static void tt_ws_lost(tt_ws *ws) {
    if (ws->lost_taken) {
        ws->code = 1005;
        tt_drop_str(&ws->reason);
        ws->reason = tt_no_str();
    }
    ws->lost_taken = true;
}

static int64_t tt_web_ws_take(int64_t handle, int line) {
    (void)line;
    tt_ws *ws = tt_ws_get(handle);
    if (ws == NULL) return 3;
    int kind = ws->kind;
    if (kind == TT_WSK_NONE) return 3;
    ws->kind = TT_WSK_NONE;
    if (kind == TT_WSK_LOST) tt_ws_lost(ws);
    tt_ws_next(ws);
    return kind;
}

static tt_str tt_web_ws_text(int64_t handle, int line) {
    (void)line;
    tt_ws *ws = tt_ws_get(handle);
    tt_str text = ws == NULL ? tt_no_str() : ws->msg;
    if (ws != NULL) ws->msg = tt_no_str();
    return text;
}

static tt_bytes tt_web_ws_bytes(int64_t handle, int line) { return tt_web_ws_text(handle, line); }

static int64_t tt_web_ws_code(int64_t handle, int line) {
    (void)line;
    tt_ws *ws = tt_ws_get(handle);
    return ws == NULL ? 1006 : ws->code;
}

static tt_str tt_web_ws_reason(int64_t handle, int line) {
    (void)line;
    tt_ws *ws = tt_ws_get(handle);
    return ws == NULL ? tt_no_str() : tt_copy_str(&ws->reason);
}

static void tt_web_ws_header(int64_t handle, tt_bytes *name, tt_bytes *value, int line) {
    tt_ws *ws = tt_ws_get(handle);
    if (ws == NULL) return;
    if (!tt_http_token(name->ptr, name->len) || !tt_http_text(value->ptr, value->len)) {
        tt_raise(TT_VALUE_ERROR, "a header of the websocket answer is a token and a text without line breaks", line);
        return;
    }
    tt_http_lower(&ws->extra, name->ptr, name->len);
    tt_text_put(&ws->extra, ": ", 2);
    tt_text_put(&ws->extra, value->ptr, (size_t)value->len);
    tt_text_put(&ws->extra, "\r\n", 2);
}

static void tt_ws_open_answer(tt_hconn *c, tt_ws *ws, const tt_str *subprotocol) {
    tt_text *o = &c->out;
    tt_http_put(o, "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n");
    tt_http_put(o, "Sec-WebSocket-Accept: ");
    tt_text_put(o, ws->accept, sizeof ws->accept);
    tt_http_put(o, "\r\nserver: uvicorn\r\ndate: ");
    tt_http_put(o, tt_http_date());
    tt_http_put(o, "\r\n");
    tt_text_put(o, ws->extra.ptr, ws->extra.len);
    if (subprotocol->len > 0) {
        tt_http_put(o, "Sec-WebSocket-Protocol: ");
        tt_text_put(o, subprotocol->ptr, (size_t)subprotocol->len);
        tt_http_put(o, "\r\n");
    }
    tt_http_put(o, "\r\n");
}

static int64_t tt_web_ws_accept(int64_t handle, tt_str *subprotocol, int line) {
    tt_ws *ws = tt_ws_get(handle);
    if (ws == NULL || ws->gone || ws->dead) return 1;
    if (subprotocol->len > 0 && !tt_http_token(subprotocol->ptr, subprotocol->len)) {
        tt_raise(TT_VALUE_ERROR, "a subprotocol is a token", line);
        return 1;
    }
    tt_ws_open_answer(ws->conn, ws, subprotocol);
    ws->app = TT_WSA_OPEN;
    ws->opened = true;
    tt_ws_rest(ws);
    tt_ws_access(ws->conn, "[accepted]");
    tt_http_info("connection open");
    tt_ws_drain(ws->conn, ws);
    return ws->dead ? 1 : 0;
}

static int64_t tt_ws_send(tt_ws *ws, int op, const char *p, int64_t n) {
    if (ws == NULL) return 1;
    if (ws->app == TT_WSA_NEW) return 3;
    if (ws->app == TT_WSA_CLOSED) return 2;
    if (ws->gone || ws->dead) return 1;
    tt_ws_send_frame(ws->conn, ws, op, (const unsigned char *)p, n);
    return ws->dead ? 1 : 0;
}

static int64_t tt_web_ws_send_text(int64_t handle, tt_str *text, int line) {
    (void)line;
    return tt_ws_send(tt_ws_get(handle), TT_WSO_TEXT, text->ptr, text->len);
}

static int64_t tt_web_ws_send_bytes(int64_t handle, tt_bytes *data, int line) {
    (void)line;
    return tt_ws_send(tt_ws_get(handle), TT_WSO_BINARY, data->ptr, data->len);
}

static int64_t tt_web_ws_close(int64_t handle, int64_t code, tt_str *reason, int line) {
    (void)line;
    tt_ws *ws = tt_ws_get(handle);
    if (ws == NULL) return 1;
    if (ws->app == TT_WSA_CLOSED) return 2;
    if (ws->app == TT_WSA_NEW) {
        tt_ws_reject(ws->conn, ws, 403, "", NULL);
        return 0;
    }
    if (!tt_ws_code_valid(code) || reason->len > 123) return 3;
    ws->app = TT_WSA_CLOSED;
    if (ws->left && !ws->shut && !ws->dead) return 0;
    if (ws->gone || ws->dead) return 1;
    tt_ws_close_frame(ws, code, reason->ptr, (size_t)reason->len);
    tt_ws_gone(ws, code, reason->ptr, (size_t)reason->len);
    return ws->dead ? 1 : 0;
}

static tt_ws *tt_ws_of(void *request) { return tt_web_of(request)->request->ws; }

static void tt_web_ws_abort(void *request, int64_t code, tt_str *reason, int line) {
    tt_ws *ws = tt_ws_of(request);
    if (ws != NULL && ws->app != TT_WSA_CLOSED) tt_web_ws_close(ws->handle, code, reason, line);
}

static void tt_web_ws_refuse(void *request, tt_str *url, int line) {
    (void)line;
    tt_ws *ws = tt_ws_of(request);
    if (ws == NULL || ws->app != TT_WSA_NEW) return;
    if (url->len == 0) tt_ws_reject(ws->conn, ws, 400, "Invalid host header", NULL);
    else tt_ws_reject(ws->conn, ws, 307, "", url);
}

static bool tt_web_ws_reply(void *request, int line) {
    (void)line;
    tt_ws *ws = tt_ws_of(request);
    if (ws == NULL || ws->app != TT_WSA_NEW) return false;
    tt_hconn *c = ws->conn;
    size_t start = c->out.len;
    c->close_req = true;
    if (!tt_http_frame(c)) {
        c->out.len = start;
        return false;
    }
    tt_ws_told(c, c->resp.status);
    tt_ws_refused(ws);
    return true;
}

static void tt_web_ws_fail(void *request, tt_exception *e, int line) {
    (void)line;
    tt_ws *ws = tt_ws_of(request);
    tt_http_report_copy(e);
    if (ws != NULL) ws->failed = true;
}

static const tt_http_upgrades tt_ws_upgrades = {tt_ws_upgrade, tt_ws_poll, tt_ws_release, tt_ws_free_all};
