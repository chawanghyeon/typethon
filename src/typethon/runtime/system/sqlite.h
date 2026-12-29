#include <limits.h>
#include <sqlite3.h>

enum { TT_SQ_INT = 1, TT_SQ_FLOAT, TT_SQ_TEXT, TT_SQ_BLOB, TT_SQ_NULL, TT_SQ_OTHER, TT_SQ_FAR };

typedef struct {
    int64_t refs;
    bool cursor, named;
} tt_sq_head;

typedef struct {
    tt_sq_head head;
    sqlite3 *db;
    bool implicit;
    const char *begin;
    tt_exception *failed;
} tt_sq_conn;

typedef struct {
    tt_sq_head head;
    tt_sq_conn *conn;
    sqlite3_stmt *st;
    bool closed, dml, has_rowid, described;
    int64_t rowcount, rowid;
    tt_str columns;
} tt_sq_cursor;

typedef struct {
    tt_sq_head *obj;
} tt_sqlite;

typedef struct {
    const char *p;
    int64_t len, at, rows;
    bool named, none;
} tt_sq_in;

typedef struct {
    const char *key, *p;
    int64_t klen, n;
    double f;
    int kind;
} tt_sq_arg;

static void tt_sq_release(tt_sq_head *h);

static void tt_drop_sqlite(tt_sqlite *s) {
    if (s->obj) tt_sq_release(s->obj);
    s->obj = NULL;
}

static tt_sqlite tt_copy_sqlite(tt_sqlite *s) {
    if (s->obj) s->obj->refs++;
    return *s;
}

static tt_sq_conn *tt_sq_conn_of(tt_sqlite *s) { return (tt_sq_conn *)s->obj; }

static tt_sq_cursor *tt_sq_cursor_of(tt_sqlite *s) { return (tt_sq_cursor *)s->obj; }

static void tt_sq_end(tt_sq_cursor *c) {
    sqlite3_finalize(c->st);
    c->st = NULL;
}

static void tt_sq_forget(tt_sq_conn *c) {
    if (!c->failed) return;
    tt_drop_exception(c->failed);
    tt_free(c->failed);
    c->failed = NULL;
}

static void tt_sq_release(tt_sq_head *h) {
    if (--h->refs > 0) return;
    if (!h->cursor) {
        tt_sq_conn *conn = (tt_sq_conn *)h;
        tt_sq_forget(conn);
        if (conn->db) sqlite3_close_v2(conn->db);
        tt_free(conn);
        return;
    }
    tt_sq_cursor *c = (tt_sq_cursor *)h;
    tt_sq_end(c);
    tt_sq_release(&c->conn->head);
    tt_drop_str(&c->columns);
    tt_free(c);
}

static tt_error tt_sq_kind(int code) {
    switch (code) {
    case SQLITE_INTERNAL:
    case SQLITE_NOTFOUND: return TT_SQ_INTERNALERROR;
    case SQLITE_NOMEM: return TT_MEMORY_ERROR;
    case SQLITE_ERROR:
    case SQLITE_PERM:
    case SQLITE_ABORT:
    case SQLITE_BUSY:
    case SQLITE_LOCKED:
    case SQLITE_READONLY:
    case SQLITE_INTERRUPT:
    case SQLITE_IOERR:
    case SQLITE_FULL:
    case SQLITE_CANTOPEN:
    case SQLITE_PROTOCOL:
    case SQLITE_EMPTY:
    case SQLITE_SCHEMA: return TT_SQ_OPERATIONALERROR;
    case SQLITE_TOOBIG: return TT_SQ_DATAERROR;
    case SQLITE_CONSTRAINT:
    case SQLITE_MISMATCH: return TT_SQ_INTEGRITYERROR;
    case SQLITE_MISUSE:
    case SQLITE_RANGE: return TT_SQ_INTERFACEERROR;
    default: return TT_SQ_DATABASEERROR;
    }
}

static void tt_sq_fail(sqlite3 *db, int line) {
    tt_error kind = tt_sq_kind(sqlite3_errcode(db));
    const char *said = sqlite3_errmsg(db);
    if (tt_decodes(said, (int64_t)strlen(said), line)) tt_raise(kind, said, line);
}

static bool tt_sq_exec(sqlite3 *db, const char *sql, int line) {
    if (sqlite3_exec(db, sql, NULL, NULL, NULL) == SQLITE_OK) return true;
    tt_sq_fail(db, line);
    return false;
}

static bool tt_sq_alive(tt_sq_conn *c, int line) {
    if (c->db) return true;
    tt_raise(TT_SQ_PROGRAMMINGERROR, "Cannot operate on a closed database.", line);
    return false;
}

static bool tt_sq_usable(tt_sq_cursor *c, int line) {
    if (!c->closed) return tt_sq_alive(c->conn, line);
    tt_raise(TT_SQ_PROGRAMMINGERROR, "Cannot operate on a closed cursor.", line);
    return false;
}

static const char *tt_sq_begin_text(tt_str *level) {
    if (level->len == 0) return "BEGIN ";
    return level->ptr[0] == 'D' ? "BEGIN DEFERRED" : level->ptr[0] == 'I' ? "BEGIN IMMEDIATE" : "BEGIN EXCLUSIVE";
}

static tt_sqlite tt_sqlite_open(tt_str *path, double timeout, tt_str *level, bool implicit, bool uri, int line) {
    tt_sqlite none = {NULL};
    sqlite3 *db = NULL;
    char *name = tt_path_cstr(path, line);
    if (name == NULL) return none;
    int flags = SQLITE_OPEN_READWRITE | SQLITE_OPEN_CREATE | (uri ? SQLITE_OPEN_URI : 0);
    int rc = sqlite3_open_v2(name, &db, flags, NULL);
    tt_free(name);
    if (rc != SQLITE_OK) {
        if (db) tt_sq_fail(db, line);
        else tt_raise(TT_MEMORY_ERROR, "out of memory", line);
        sqlite3_close_v2(db);
        return none;
    }
    sqlite3_busy_timeout(db, tt_near_int(timeout * 1000.0));
    tt_sq_conn *c = tt_alloc(sizeof(tt_sq_conn));
    *c = (tt_sq_conn){{1, false, false}, db, implicit, tt_sq_begin_text(level), NULL};
    return (tt_sqlite){&c->head};
}

static bool tt_sq_settled(tt_sq_conn *c, int line) {
    if (!c->failed) return true;
    if (!sqlite3_get_autocommit(c->db)) tt_sq_exec(c->db, "ROLLBACK", line);
    tt_reraise(c->failed);
    tt_sq_forget(c);
    return false;
}

static tt_sqlite tt_sqlite_cursor(tt_sqlite *conn, int line) {
    tt_sqlite none = {NULL};
    tt_sq_conn *c = tt_sq_conn_of(conn);
    if (!tt_sq_alive(c, line)) return none;
    tt_sq_cursor *k = tt_alloc(sizeof(tt_sq_cursor));
    *k = (tt_sq_cursor){.head = {1, true, c->head.named}, .conn = c, .rowcount = -1, .columns = tt_literal(0, 0, 0)};
    c->head.refs++;
    return (tt_sqlite){&k->head};
}

static tt_sqlite tt_sqlite_share(tt_sqlite *h, int line) {
    h->obj->refs++;
    return *h;
}

static void tt_sqlite_commit(tt_sqlite *h, int line) {
    tt_sq_conn *c = tt_sq_conn_of(h);
    if (!tt_sq_alive(c, line) || !tt_sq_settled(c, line)) return;
    if (!sqlite3_get_autocommit(c->db)) tt_sq_exec(c->db, "COMMIT", line);
}

static void tt_sqlite_rollback(tt_sqlite *h, int line) {
    tt_sq_conn *c = tt_sq_conn_of(h);
    tt_sq_forget(c);
    if (tt_sq_alive(c, line) && !sqlite3_get_autocommit(c->db)) tt_sq_exec(c->db, "ROLLBACK", line);
}

static void tt_sqlite_close(tt_sqlite *h, int line) {
    tt_sq_conn *c = tt_sq_conn_of(h);
    if (c->db) sqlite3_close_v2(c->db);
    c->db = NULL;
}

static bool tt_sqlite_in_transaction(tt_sqlite *h, int line) {
    tt_sq_conn *c = tt_sq_conn_of(h);
    return tt_sq_alive(c, line) && !sqlite3_get_autocommit(c->db);
}

static int64_t tt_sqlite_total_changes(tt_sqlite *h, int line) {
    tt_sq_conn *c = tt_sq_conn_of(h);
    return tt_sq_alive(c, line) ? (int64_t)sqlite3_total_changes(c->db) : 0;
}

static void tt_sqlite_close_cursor(tt_sqlite *h, int line) {
    tt_sq_cursor *c = tt_sq_cursor_of(h);
    if (!tt_sq_alive(c->conn, line)) return;
    c->closed = true;
    tt_sq_end(c);
}

static int64_t tt_sqlite_rowcount(tt_sqlite *h, int line) { return tt_sq_cursor_of(h)->rowcount; }

static int64_t tt_sqlite_lastrowid(tt_sqlite *h, int line) { return tt_sq_cursor_of(h)->rowid; }

static bool tt_sqlite_has_lastrowid(tt_sqlite *h, int line) { return tt_sq_cursor_of(h)->has_rowid; }

static void tt_sqlite_name_rows(tt_sqlite *h, int line) { h->obj->named = true; }

static bool tt_sqlite_names_rows(tt_sqlite *h, int line) { return h->obj->named; }

static tt_str tt_sqlite_names(tt_sqlite *h, int line) {
    return tt_copy_str(&tt_sq_cursor_of(h)->columns);
}

static bool tt_sqlite_described(tt_sqlite *h, int line) { return tt_sq_cursor_of(h)->described; }

static void tt_sq_describe(tt_sq_cursor *c, int line) {
    tt_text names = {0};
    int count = sqlite3_column_count(c->st);
    for (int i = 0; i < count; i++) {
        const char *name = sqlite3_column_name(c->st, i);
        if (i) tt_text_put(&names, "", 1);
        tt_text_put(&names, name, strlen(name));
    }
    c->described = count > 0;
    c->columns = tt_outside_text(&names, line);
}

static const char *tt_sq_skip(const char *p, const char *end) {
    while (p < end) {
        if (tt_isspace((unsigned char)*p)) {
            p++;
        } else if (p + 1 < end && p[0] == '-' && p[1] == '-') {
            while (p < end && *p != '\n') p++;
        } else if (p + 1 < end && p[0] == '/' && p[1] == '*') {
            for (p += 2; p + 1 < end && !(p[0] == '*' && p[1] == '/'); p++) {}
            p = p + 1 < end ? p + 2 : end;
        } else {
            break;
        }
    }
    return p;
}

static bool tt_sq_starts(const char *p, const char *end, const char *word) {
    for (; *word; word++, p++)
        if (p >= end || tt_tolower((unsigned char)*p) != *word) return false;
    return true;
}

static bool tt_sq_is_dml(const char *p, const char *end) {
    p = tt_sq_skip(p, end);
    return tt_sq_starts(p, end, "insert") || tt_sq_starts(p, end, "update") || tt_sq_starts(p, end, "delete") ||
           tt_sq_starts(p, end, "replace");
}

static bool tt_sq_prepare(sqlite3 *db, tt_str *sql, sqlite3_stmt **st, const char **tail, int line) {
    const char *end = sql->ptr + sql->len;
    if (sql->len > INT_MAX) {
        tt_raise(TT_SQ_DATAERROR, "query string is too large", line);
        return false;
    }
    if (sql->len && memchr(sql->ptr, 0, (size_t)sql->len)) {
        tt_raise(TT_SQ_PROGRAMMINGERROR, "the query contains a null character", line);
        return false;
    }
    if (sqlite3_prepare_v2(db, sql->ptr, (int)sql->len, st, tail) != SQLITE_OK) {
        tt_sq_fail(db, line);
        return false;
    }
    if (!*st || tt_sq_skip(*tail, end) == end) return true;
    sqlite3_finalize(*st);
    *st = NULL;
    tt_raise(TT_SQ_PROGRAMMINGERROR, "You can only execute one statement at a time.", line);
    return false;
}

static int64_t tt_sq_int(tt_sq_in *in) {
    int64_t v = 0;
    memcpy(&v, in->p + in->at, sizeof v);
    in->at += (int64_t)sizeof v;
    return v;
}

static const char *tt_sq_span(tt_sq_in *in, int64_t n) {
    const char *r = in->p + in->at;
    in->at += n;
    return r;
}

static void tt_sq_open_in(tt_sq_in *in, tt_bytes *b, bool many) {
    *in = (tt_sq_in){b->ptr, b->len, 0, 1, false, b->len == 0};
    if (in->none) in->rows = many ? 0 : 1;
    if (in->none) return;
    in->named = tt_sq_span(in, 1)[0] == 'N';
    in->rows = tt_sq_int(in);
}

static tt_sq_arg *tt_sq_row(tt_sq_in *in, int64_t *count) {
    *count = in->none ? 0 : tt_sq_int(in);
    tt_sq_arg *args = *count ? tt_alloc((size_t)tt_size(0, *count, (int64_t)sizeof(tt_sq_arg))) : NULL;
    for (int64_t i = 0; i < *count; i++) {
        tt_sq_arg *a = &args[i];
        *a = (tt_sq_arg){0};
        if (in->named) {
            a->klen = tt_sq_int(in);
            a->key = tt_sq_span(in, a->klen);
        }
        a->kind = (unsigned char)tt_sq_span(in, 1)[0];
        if (a->kind == TT_SQ_INT) a->n = tt_sq_int(in);
        if (a->kind == TT_SQ_FLOAT) memcpy(&a->f, tt_sq_span(in, (int64_t)sizeof a->f), sizeof a->f);
        if (a->kind == TT_SQ_TEXT || a->kind == TT_SQ_BLOB || a->kind == TT_SQ_OTHER) {
            a->n = tt_sq_int(in);
            a->p = tt_sq_span(in, a->n);
        }
    }
    return args;
}

static int tt_sq_bind_one(sqlite3_stmt *st, int i, tt_sq_arg *a) {
    static const char empty[1] = {0};
    const char *p = a->n ? a->p : empty;
    if (a->kind == TT_SQ_INT) return sqlite3_bind_int64(st, i, a->n);
    if (a->kind == TT_SQ_FLOAT) return sqlite3_bind_double(st, i, a->f);
    if (a->kind == TT_SQ_TEXT) return sqlite3_bind_text64(st, i, p, (sqlite3_uint64)a->n, SQLITE_TRANSIENT, SQLITE_UTF8);
    if (a->kind == TT_SQ_BLOB) return sqlite3_bind_blob64(st, i, p, (sqlite3_uint64)a->n, SQLITE_TRANSIENT);
    return sqlite3_bind_null(st, i);
}

static tt_sq_arg *tt_sq_named(sqlite3_stmt *st, int i, tt_sq_arg *args, int64_t count, int line) {
    const char *name = sqlite3_bind_parameter_name(st, i);
    if (!name) {
        tt_raise_said(TT_SQ_PROGRAMMINGERROR, line, "Binding %d has no name, but you supplied a dictionary (which has only names).", i);
        return NULL;
    }
    size_t n = strlen(name + 1);
    for (int64_t k = 0; k < count; k++)
        if ((size_t)args[k].klen == n && memcmp(args[k].key, name + 1, n) == 0) return &args[k];
    tt_raise_said(TT_SQ_PROGRAMMINGERROR, line, "You did not supply a value for binding parameter :%s.", name + 1);
    return NULL;
}

static bool tt_sq_bindable(tt_sq_arg *a, int i, int line) {
    const char *format = "Error binding parameter %d: type '%.*s' is not supported";
    if (a->kind == TT_SQ_OTHER) tt_raise_said(TT_SQ_PROGRAMMINGERROR, line, format, i, (int)a->n, a->p);
    if (a->kind == TT_SQ_FAR) tt_raise(TT_OVERFLOW_ERROR, "Python int too large to convert to SQLite INTEGER", line);
    return a->kind != TT_SQ_OTHER && a->kind != TT_SQ_FAR;
}

static bool tt_sq_bind_all(sqlite3 *db, sqlite3_stmt *st, tt_sq_arg *args, int64_t count, bool named, int line) {
    int need = sqlite3_bind_parameter_count(st);
    if (!named && count != need) {
        tt_raise_said(TT_SQ_PROGRAMMINGERROR, line, "Incorrect number of bindings supplied. The current statement uses %d, and there are %lld supplied.", need, (long long)count);
        return false;
    }
    for (int i = 1; i <= need; i++) {
        tt_sq_arg *a = named ? tt_sq_named(st, i, args, count, line) : &args[i - 1];
        if (!a || !tt_sq_bindable(a, i, line)) return false;
        if (tt_sq_bind_one(st, i, a) == SQLITE_OK) continue;
        tt_sq_fail(db, line);
        return false;
    }
    return true;
}

static bool tt_sq_step(tt_sq_cursor *c, int line) {
    int rc = sqlite3_step(c->st);
    if (rc == SQLITE_DONE && c->dml) c->rowcount += sqlite3_changes(c->conn->db);
    if (rc != SQLITE_DONE && rc != SQLITE_ROW) tt_sq_fail(c->conn->db, line);
    return rc == SQLITE_ROW;
}

static bool tt_sq_once(tt_sq_cursor *c, tt_sq_in *in, int line) {
    int64_t count = 0;
    sqlite3_reset(c->st);
    sqlite3_clear_bindings(c->st);
    tt_sq_arg *args = tt_sq_row(in, &count);
    bool ok = tt_sq_bind_all(c->conn->db, c->st, args, count, in->named, line);
    tt_free(args);
    return ok && tt_sq_step(c, line);
}

static void tt_sq_run(tt_sq_cursor *c, tt_bytes *params, bool many, int line) {
    tt_sq_conn *conn = c->conn;
    if (conn->implicit && c->dml && sqlite3_get_autocommit(conn->db) && !tt_sq_exec(conn->db, conn->begin, line)) return;
    tt_sq_in in;
    bool row = false;
    tt_sq_open_in(&in, params, many);
    for (int64_t r = 0; !tt_unwinding && r < in.rows; r++) row = tt_sq_once(c, &in, line);
    if (!tt_unwinding && sqlite3_column_count(c->st)) tt_sq_describe(c, line);
    if (many || !row) tt_sq_end(c);
    if (tt_unwinding || many) return;
    c->rowid = sqlite3_last_insert_rowid(conn->db);
    c->has_rowid = true;
}

static void tt_sqlite_execute(tt_sqlite *h, tt_str *sql, tt_bytes *params, bool many, int line) {
    tt_sq_cursor *c = tt_sq_cursor_of(h);
    if (!tt_sq_usable(c, line) || !tt_sq_settled(c->conn, line)) return;
    tt_sq_end(c);
    c->rowcount = -1;
    c->described = false;
    tt_drop_str(&c->columns);
    c->columns = tt_literal(0, 0, 0);
    const char *tail = NULL;
    if (!tt_sq_prepare(c->conn->db, sql, &c->st, &tail, line) || !c->st) return;
    if (many && sqlite3_stmt_readonly(c->st)) {
        tt_sq_end(c);
        tt_raise(TT_SQ_PROGRAMMINGERROR, "executemany() can only execute DML statements.", line);
        return;
    }
    c->dml = tt_sq_is_dml(sql->ptr, sql->ptr + sql->len);
    c->rowcount = c->dml ? 0 : -1;
    tt_sq_run(c, params, many, line);
    if (!tt_unwinding) return;
    tt_sq_end(c);
    c->rowcount = -1;
}

static void tt_sqlite_settle(tt_sqlite *h, int line) {
    tt_sq_conn *c = tt_sq_conn_of(h);
    if (c->db) tt_sq_settled(c, line);
}

static void tt_sqlite_later(tt_sqlite *h, tt_str *sql, tt_bytes *params, int line) {
    tt_sq_conn *c = tt_sq_cursor_of(h)->conn;
    if (c->failed) return;
    tt_sqlite_execute(h, sql, params, false, line);
    if (!tt_unwinding) return;
    c->failed = tt_alloc(sizeof(tt_exception));
    *c->failed = tt_take();
    tt_unwinding = false;
}

static void tt_sqlite_script(tt_sqlite *h, tt_str *script, int line) {
    tt_sq_cursor *c = tt_sq_cursor_of(h);
    char *text = tt_text_cstr(script, line);
    if (text == NULL || !tt_sq_usable(c, line)) {
        tt_free(text);
        return;
    }
    sqlite3 *db = c->conn->db;
    if (!sqlite3_get_autocommit(db)) tt_sq_exec(db, "COMMIT", line);
    const char *at = text;
    while (*at && !tt_unwinding) {
        sqlite3_stmt *st = NULL;
        if (sqlite3_prepare_v2(db, at, -1, &st, &at) != SQLITE_OK) {
            tt_sq_fail(db, line);
            break;
        }
        int rc = st ? sqlite3_step(st) : SQLITE_DONE;
        while (rc == SQLITE_ROW) rc = sqlite3_step(st);
        if (rc != SQLITE_DONE) tt_sq_fail(db, line);
        sqlite3_finalize(st);
    }
    tt_free(text);
}

static bool tt_sq_readable(tt_sq_cursor *c, int i, int line) {
    if (sqlite3_column_type(c->st, i) != SQLITE_TEXT) return true;
    const char *p = (const char *)sqlite3_column_text(c->st, i);
    int64_t n = sqlite3_column_bytes(c->st, i), end = 0;
    const char *why = "";
    if (tt_utf8_broken(p, n, 0, &end, &why) == n) return true;
    char said[199];
    tt_text shown = {0};
    snprintf(said, sizeof said, "Could not decode to UTF-8 column '%s' with text '%s'", sqlite3_column_name(c->st, i), p);
    for (const char *s = said; *s; s++) tt_text_put(&shown, (unsigned char)*s < 0x80 ? s : "\xEF\xBF\xBD", (unsigned char)*s < 0x80 ? 1 : 3);
    tt_raise_text(TT_SQ_OPERATIONALERROR, &shown, shown.len, line);
    return false;
}

static bool tt_sq_columns(tt_sq_cursor *c, int want, int line) {
    int n = sqlite3_column_count(c->st);
    for (int i = 0; i < n; i++)
        if (!tt_sq_readable(c, i, line)) return false;
    if (n == want) return true;
    tt_raise_said(TT_SQ_DATAERROR, line, "the query returns %d columns, but the row type has %d", n, want);
    return false;
}

static const char *tt_sq_kind_name(int kind) {
    static const char *const names[] = {"", "int", "float", "str", "bytes", "None"};
    return names[kind];
}

static int tt_sq_column_kind(tt_sq_cursor *c, int i) { return sqlite3_column_type(c->st, i); }

static bool tt_sq_expect(tt_sq_cursor *c, int i, int mask, const char *want, int line) {
    int kind = tt_sq_column_kind(c, i);
    if (mask & (1 << kind)) return true;
    tt_raise_said(TT_SQ_DATAERROR, line, "column %d (%s) holds %s, but the row type says %s", i, sqlite3_column_name(c->st, i), tt_sq_kind_name(kind), want);
    return false;
}

static bool tt_sq_null(tt_sq_cursor *c, int i) { return tt_sq_column_kind(c, i) == SQLITE_NULL; }

static const char *tt_sq_chars(tt_sq_cursor *c, int i) {
    return sqlite3_column_type(c->st, i) == SQLITE_TEXT ? (const char *)sqlite3_column_text(c->st, i) : sqlite3_column_blob(c->st, i);
}

static void tt_sq_next(tt_sq_cursor *c, int line) {
    if (!tt_sq_step(c, line)) tt_sq_end(c);
}

static void tt_sq_put_head(tt_text *t, char shape, int64_t rows) {
    tt_text_put(t, &shape, 1);
    tt_text_put(t, (const char *)&rows, sizeof rows);
}

static void tt_sq_put_count(tt_text *t, int64_t n) { tt_text_put(t, (const char *)&n, sizeof n); }

static void tt_sq_put_kind(tt_text *t, int kind) {
    char k = (char)kind;
    tt_text_put(t, &k, 1);
}

static void tt_sq_put_int(tt_text *t, int64_t v) {
    tt_sq_put_kind(t, TT_SQ_INT);
    tt_sq_put_count(t, v);
}

static void tt_sq_put_float(tt_text *t, double v) {
    tt_sq_put_kind(t, TT_SQ_FLOAT);
    tt_text_put(t, (const char *)&v, sizeof v);
}

static void tt_sq_put_key(tt_text *t, tt_str *key) {
    tt_sq_put_count(t, key->len);
    tt_text_put(t, key->ptr, (size_t)key->len);
}

static void tt_sq_put_text(tt_text *t, tt_str *s, int kind) {
    tt_sq_put_kind(t, kind);
    tt_sq_put_key(t, s);
}

static void tt_sq_put_null(tt_text *t) { tt_sq_put_kind(t, TT_SQ_NULL); }

static tt_bytes tt_sq_packed(tt_text *t) {
    tt_bytes r = tt_bytes_new(t->ptr, tt_unwinding ? 0 : (int64_t)t->len);
    tt_free(t->ptr);
    return r;
}
