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

static const tt_str *tt_web_data(const tt_form_item *it) { return it->is_file ? &it->data : &it->text; }

static tt_bytes tt_web_file_bytes(const tt_form_item *it) {
    const tt_str *held = tt_web_data(it);
    return tt_bytes_new(held->ptr, held->len);
}

static bool tt_web_not_file(tt_errors *e, const tt_loc *loc, tt_str *text) {
    const char *msg = "Value error, Expected UploadFile, received: <class 'str'>";
    tt_json input = tt_v_text_node(text);
    tt_errors_add(e, "value_error", loc, tt_str_view(msg, (int64_t)strlen(msg)), &input, tt_ascii_view("{\"error\":{}}", 12));
    return false;
}

static tt_json tt_web_data_node(tt_web_ctx *c, const tt_form_item *it) {
    const tt_str *held = tt_web_data(it);
    return tt_web_kept(c, tt_decoded(held->ptr, held->len, TT_UTF8_CODEC, TT_REPLACE_ERRORS));
}

static bool tt_web_data_fits(tt_web_ctx *c, const tt_cons *limits, const tt_form_item *it, const tt_loc *at) {
    int64_t n = tt_web_data(it)->len;
    bool few = limits->min_len >= 0 && n < limits->min_len;
    if (!few && (limits->max_len < 0 || n <= limits->max_len)) return true;
    long long limit = (long long)(few ? limits->min_len : limits->max_len);
    char ctx[64];
    snprintf(ctx, sizeof ctx, "{\"%s_length\":%lld}", few ? "min" : "max", limit);
    tt_json input = tt_web_data_node(c, it);
    tt_errors_addf(&c->errors, few ? "bytes_too_short" : "bytes_too_long", at, &input, ctx, "Data should have at %s %lld byte%s", few ? "least" : "most", limit, limit == 1 ? "" : "s");
    return false;
}

static bool tt_web_files_fit(tt_web_ctx *c, const tt_cons *limits, tt_form_item **found, int64_t n, bool data, const tt_loc *at) {
    if (n >= limits->min_len && (limits->max_len < 0 || n <= limits->max_len)) return true;
    tt_json list = {.kind = TT_JSON_LIST, .len = n};
    list.items = tt_json_new(&c->doc, (size_t)tt_size(0, n, (int64_t)sizeof(tt_json)));
    for (int64_t i = 0; i < n; i++) list.items[i] = data ? tt_web_data_node(c, found[i]) : tt_web_form_node(c, found[i]);
    return tt_v_check_items(limits, n, "List", &list, &c->errors, at);
}

static tt_json tt_web_sent_form(tt_web_ctx *c) {
    tt_json held;
    tt_web_object(c, TT_IN_FORM, NULL, 0, &held);
    for (int64_t i = 0; i < held.len; i++) {
        tt_json *value = &held.items[i];
        if (value->kind == TT_JSON_LIST) *value = value->items[value->len - 1];
    }
    return held;
}

static tt_str tt_web_body_json(void *request, bool form, int line) {
    (void)line;
    tt_web_ctx *c = tt_web_of(request);
    const tt_str *text = &c->request->body;
    tt_text out = {0};
    tt_json held = {.kind = TT_JSON_NULL};
    if (form) held = tt_web_sent_form(c);
    else if (c->body) held = *c->body;
    if (!form && !c->body && c->doc.code != TT_JE_NONE) tt_json_put_str(&out, text->ptr, text->len);
    else tt_json_put_node(&out, &held, true);
    return tt_text_take(&out);
}
