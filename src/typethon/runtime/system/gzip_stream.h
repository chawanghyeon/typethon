typedef struct {
    tt_deflate base;
    z_stream z;
    tt_str before;
    bool had;
} tt_gzip_state;

static const char tt_gzip_token[] = "Accept-Encoding";

static void tt_gzip_run(z_stream *z, int flush, tt_text *out) {
    unsigned char buf[16384];
    do {
        z->next_out = buf;
        z->avail_out = sizeof buf;
        deflate(z, flush);
        tt_text_put(out, (const char *)buf, sizeof buf - z->avail_out);
    } while (z->avail_out == 0);
}

static void tt_gzip_feed(tt_deflate *d, const char *p, int64_t n, bool last, tt_text *out) {
    tt_gzip_state *g = (tt_gzip_state *)d;
    if (!d->zipped) {
        tt_text_put(out, p, (size_t)n);
        return;
    }
    g->z.next_in = (Bytef *)p;
    for (g->z.avail_in = tt_zlib_piece(&n); n; g->z.avail_in = tt_zlib_piece(&n)) tt_gzip_run(&g->z, Z_NO_FLUSH, out);
    if (last) {
        tt_gzip_run(&g->z, Z_FINISH, out);
        return;
    }
    tt_gzip_run(&g->z, Z_NO_FLUSH, out);
    tt_gzip_run(&g->z, Z_SYNC_FLUSH, out);
}

static void tt_gzip_cut(tt_response *r, int64_t i) {
    tt_drop_str(&r->headers[i].name);
    tt_drop_str(&r->headers[i].value);
    r->header_count--;
    for (; i < r->header_count; i++) r->headers[i] = r->headers[i + 1];
}

static int64_t tt_gzip_find(tt_response *r, const char *name, const char *value) {
    int64_t at = 0;
    for (; at < r->header_count; at++) {
        tt_header *h = &r->headers[at];
        bool same = value == NULL || tt_http_ieq(h->value.ptr, h->value.len, value);
        if (tt_http_ieq(h->name.ptr, h->name.len, name) && same) return at;
    }
    return -1;
}

static bool tt_gzip_added(tt_gzip_state *g, tt_str *v) {
    int64_t start = g->had ? g->before.len + 2 : 0, end = start + (int64_t)sizeof tt_gzip_token - 1;
    if (v->len < end || (v->len > end && (v->len < end + 2 || memcmp(v->ptr + end, ", ", 2) != 0))) return false;
    if (g->had && (memcmp(v->ptr, g->before.ptr, (size_t)g->before.len) != 0 || memcmp(v->ptr + g->before.len, ", ", 2) != 0))
        return false;
    return memcmp(v->ptr + start, tt_gzip_token, sizeof tt_gzip_token - 1) == 0;
}

static void tt_gzip_unvary(tt_gzip_state *g, tt_response *r, int64_t at) {
    tt_str *v = &r->headers[at].value;
    if (!tt_gzip_added(g, v)) return;
    int64_t end = (g->had ? g->before.len + 2 : 0) + (int64_t)sizeof tt_gzip_token - 1;
    tt_text kept = {0};
    if (g->had) tt_text_put(&kept, g->before.ptr, (size_t)g->before.len);
    int64_t from = end + (g->had ? 0 : 2), rest = v->len - from;
    if (v->len > end) tt_text_put(&kept, v->ptr + from, (size_t)rest);
    if (kept.len == 0) {
        tt_gzip_cut(r, at);
        return;
    }
    tt_str next = tt_str_new(kept.ptr, (int64_t)kept.len);
    tt_drop_str(v);
    *v = next;
    tt_free(kept.ptr);
}

static void tt_gzip_undo(tt_gzip_state *g, tt_response *r) {
    int64_t coded = g->base.zipped ? tt_gzip_find(r, "content-encoding", "gzip") : -1;
    if (coded >= 0) tt_gzip_cut(r, coded);
    int64_t vary = tt_gzip_find(r, "vary", NULL);
    if (vary >= 0) tt_gzip_unvary(g, r, vary);
}

static void tt_gzip_empty(tt_deflate *d, tt_response *r, tt_text *out) {
    if (d->minimum > 0) {
        tt_gzip_undo((tt_gzip_state *)d, r);
        return;
    }
    if (!d->zipped) return;
    char digits[24];
    tt_gzip_feed(d, "", 0, true, out);
    tt_str length = tt_int_text(digits, (int64_t)out->len);
    tt_response_header(r, "content-length", tt_str_new(length.ptr, length.len));
}

static void tt_gzip_drop(tt_deflate *d) {
    tt_gzip_state *g = (tt_gzip_state *)d;
    if (d->zipped) deflateEnd(&g->z);
    tt_drop_str(&g->before);
    tt_free(g);
}

static void tt_gzip_live(int64_t handle, int level, int64_t minimum, bool zipped, bool had, tt_str *before, int line) {
    (void)line;
    tt_web_ctx *w = (tt_web_ctx *)(intptr_t)handle;
    tt_gzip_state *g = tt_alloc(sizeof(tt_gzip_state));
    memset(g, 0, sizeof *g);
    if (zipped && deflateInit2(&g->z, level, Z_DEFLATED, 31, 8, Z_DEFAULT_STRATEGY) != Z_OK) tt_out_of_memory();
    g->base = (tt_deflate){tt_gzip_feed, tt_gzip_drop, tt_gzip_empty, minimum, false, zipped};
    g->had = had;
    g->before = tt_copy_str(before);
    if (w->zip) w->zip->drop(w->zip);
    w->zip = &g->base;
}
