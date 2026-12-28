static void tt_sq_put_any(tt_text *t, tt_JsonTree *v, int line) {
    tt_json n = tt_any_seen(v);
    if (tt_json_traits(&n) & TT_KEPT_STANDS) n = tt_json_at(&n, TT_KEPT_JSON);
    if (tt_unwinding || tt_jv_opaque(&n, line)) return;
    if (tt_json_typed(&n)) {
        tt_jv_closed(&n, line);
        return;
    }
    const char *kind = tt_jv_class(&n);
    tt_str text = n.kind == TT_JSON_STR ? tt_str_view(n.ptr, n.len) : tt_str_view(kind, (int64_t)strlen(kind));
    switch (n.kind) {
    case TT_JSON_NULL: tt_sq_put_null(t); break;
    case TT_JSON_BOOL: tt_sq_put_int(t, (int64_t)n.b); break;
    case TT_JSON_INT: n.big ? tt_sq_put_kind(t, TT_SQ_FAR) : tt_sq_put_int(t, n.i); break;
    case TT_JSON_FLOAT: tt_sq_put_float(t, n.f); break;
    default: tt_sq_put_text(t, &text, n.kind == TT_JSON_STR ? TT_SQ_TEXT : TT_SQ_OTHER);
    }
}

static tt_JsonTree tt_sq_any_cell(tt_sq_cursor *c, int i) {
    int kind = tt_sq_column_kind(c, i);
    if (kind == SQLITE_INTEGER) return tt_any_int(sqlite3_column_int64(c->st, i));
    if (kind == SQLITE_FLOAT) return tt_any_float(sqlite3_column_double(c->st, i));
    if (kind == SQLITE_TEXT) return tt_any_string(TT_JSON_STR, tt_sq_chars(c, i), sqlite3_column_bytes(c->st, i));
    return (tt_JsonTree){.head = TT_JSON_NULL};
}

static tt_JsonTree tt_sq_any_row(tt_sq_cursor *c) {
    int n = sqlite3_column_count(c->st);
    tt_JsonTree made = tt_any_room(TT_JSON_LIST, n);
    for (int i = 0; i < n; i++) tt_any_push(made.block, tt_sq_any_cell(c, i));
    return tt_any_tupled(made);
}
