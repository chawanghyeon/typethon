#include <limits.h>
#include <sqlite3.h>

enum { TT_SQ_INT = 1, TT_SQ_FLOAT, TT_SQ_TEXT, TT_SQ_BLOB, TT_SQ_NULL, TT_SQ_OTHER, TT_SQ_FAR };

typedef struct {
    int64_t refs;
    bool cursor;
} tt_sq_head;

typedef struct {
    tt_sq_head head;
    sqlite3 *db;
    bool implicit;
    const char *begin;
} tt_sq_conn;

typedef struct {
    int kind;
    int64_t n;
    double f;
    char *p;
} tt_sq_cell;

typedef struct {
    tt_sq_head head;
    tt_sq_conn *conn;
    bool closed, has_rowid;
    int64_t ncols, nrows, cap, pos, rowcount, rowid;
    char **names;
    tt_sq_cell *cells;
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

static char *tt_sq_copy(const char *s, int64_t n) {
    char *p = tt_alloc((size_t)tt_size(1, n, 1));
    if (n) memcpy(p, s, (size_t)n);
    p[n] = 0;
    return p;
}

static void tt_sq_free_rows(tt_sq_cursor *c) {
    for (int64_t i = 0; i < c->nrows * c->ncols; i++) tt_free(c->cells[i].p);
    for (int64_t i = 0; c->names && i < c->ncols; i++) tt_free(c->names[i]);
    tt_free(c->cells);
    tt_free(c->names);
    c->cells = NULL;
    c->names = NULL;
    c->nrows = c->ncols = c->cap = c->pos = 0;
}

static void tt_sq_release(tt_sq_head *h) {
    if (--h->refs > 0) return;
    if (!h->cursor) {
        tt_sq_conn *conn = (tt_sq_conn *)h;
        if (conn->db) sqlite3_close_v2(conn->db);
        tt_free(conn);
        return;
    }
    tt_sq_cursor *c = (tt_sq_cursor *)h;
    tt_sq_free_rows(c);
    tt_sq_release(&c->conn->head);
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
    *c = (tt_sq_conn){{1, false}, db, implicit, tt_sq_begin_text(level)};
    return (tt_sqlite){&c->head};
}

static tt_sqlite tt_sqlite_cursor(tt_sqlite *conn, int line) {
    tt_sqlite none = {NULL};
    tt_sq_conn *c = tt_sq_conn_of(conn);
    if (!tt_sq_alive(c, line)) return none;
    tt_sq_cursor *k = tt_alloc(sizeof(tt_sq_cursor));
    *k = (tt_sq_cursor){{1, true}, c, false, false, 0, 0, 0, 0, -1, 0, NULL, NULL};
    c->head.refs++;
    return (tt_sqlite){&k->head};
}

static tt_sqlite tt_sqlite_share(tt_sqlite *h, int line) {
    h->obj->refs++;
    return *h;
}

static void tt_sqlite_commit(tt_sqlite *h, int line) {
    tt_sq_conn *c = tt_sq_conn_of(h);
    if (tt_sq_alive(c, line) && !sqlite3_get_autocommit(c->db)) tt_sq_exec(c->db, "COMMIT", line);
}

static void tt_sqlite_rollback(tt_sqlite *h, int line) {
    tt_sq_conn *c = tt_sq_conn_of(h);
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
    tt_sq_free_rows(c);
}

static int64_t tt_sqlite_rowcount(tt_sqlite *h, int line) { return tt_sq_cursor_of(h)->rowcount; }

static int64_t tt_sqlite_lastrowid(tt_sqlite *h, int line) { return tt_sq_cursor_of(h)->rowid; }

static bool tt_sqlite_has_lastrowid(tt_sqlite *h, int line) { return tt_sq_cursor_of(h)->has_rowid; }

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

static bool tt_sq_cell_of(tt_sq_cell *cell, sqlite3_stmt *st, int i, int line) {
    cell->kind = sqlite3_column_type(st, i);
    if (cell->kind == SQLITE_INTEGER) cell->n = sqlite3_column_int64(st, i);
    if (cell->kind == SQLITE_FLOAT) cell->f = sqlite3_column_double(st, i);
    if (cell->kind != SQLITE_TEXT && cell->kind != SQLITE_BLOB) return true;
    const void *p = cell->kind == SQLITE_TEXT ? (const void *)sqlite3_column_text(st, i) : sqlite3_column_blob(st, i);
    cell->n = sqlite3_column_bytes(st, i);
    cell->p = tt_sq_copy(p, cell->n);
    if (cell->kind == SQLITE_BLOB) return true;
    int64_t end = 0;
    const char *why = "";
    if (tt_utf8_broken(cell->p, cell->n, 0, &end, &why) == cell->n) return true;
    char said[199];
    tt_text shown = {0};
    snprintf(said, sizeof said, "Could not decode to UTF-8 column '%s' with text '%s'", sqlite3_column_name(st, i), cell->p);
    for (const char *c = said; *c; c++) tt_text_put(&shown, (unsigned char)*c < 0x80 ? c : "\xEF\xBF\xBD", (unsigned char)*c < 0x80 ? 1 : 3);
    tt_raise_text(TT_SQ_OPERATIONALERROR, &shown, shown.len, line);
    return false;
}

static bool tt_sq_store(tt_sq_cursor *c, sqlite3_stmt *st, int line) {
    if (!c->names) {
        c->ncols = sqlite3_column_count(st);
        c->names = tt_alloc((size_t)tt_size(0, c->ncols, (int64_t)sizeof(char *)));
        for (int64_t i = 0; i < c->ncols; i++) c->names[i] = tt_sq_copy(sqlite3_column_name(st, (int)i), (int64_t)strlen(sqlite3_column_name(st, (int)i)));
    }
    if (c->nrows == c->cap) {
        c->cap = tt_grown(c->cap, c->nrows + 1, 8);
        c->cells = tt_realloc(c->cells, (size_t)tt_size(0, tt_size(0, c->cap, c->ncols), (int64_t)sizeof(tt_sq_cell)));
    }
    tt_sq_cell *row = &c->cells[c->nrows * c->ncols];
    for (int64_t i = 0; i < c->ncols; i++) row[i] = (tt_sq_cell){0};
    for (int64_t i = 0; i < c->ncols; i++) {
        if (tt_sq_cell_of(&row[i], st, (int)i, line)) continue;
        for (int64_t k = 0; k <= i; k++) tt_free(row[k].p);
        return false;
    }
    c->nrows++;
    return true;
}

static bool tt_sq_once(tt_sq_cursor *c, sqlite3_stmt *st, tt_sq_in *in, bool dml, int line) {
    int64_t count = 0;
    sqlite3 *db = c->conn->db;
    sqlite3_reset(st);
    sqlite3_clear_bindings(st);
    tt_sq_arg *args = tt_sq_row(in, &count);
    bool ok = tt_sq_bind_all(db, st, args, count, in->named, line);
    tt_free(args);
    int rc = SQLITE_ROW;
    while (ok && rc == SQLITE_ROW) {
        rc = sqlite3_step(st);
        ok = rc == SQLITE_ROW ? tt_sq_store(c, st, line) : rc == SQLITE_DONE;
        if (!ok && !tt_unwinding) tt_sq_fail(db, line);
        if (ok && rc == SQLITE_DONE && dml) c->rowcount += sqlite3_changes(db);
    }
    return ok;
}

static void tt_sqlite_execute(tt_sqlite *h, tt_str *sql, tt_bytes *params, bool many, int line) {
    tt_sq_cursor *c = tt_sq_cursor_of(h);
    if (!tt_sq_usable(c, line)) return;
    tt_sq_free_rows(c);
    c->rowcount = -1;
    sqlite3 *db = c->conn->db;
    sqlite3_stmt *st = NULL;
    const char *tail = NULL;
    if (!tt_sq_prepare(db, sql, &st, &tail, line) || !st) return;
    bool dml = tt_sq_is_dml(sql->ptr, sql->ptr + sql->len);
    if (many && !dml) {
        sqlite3_finalize(st);
        tt_raise(TT_SQ_PROGRAMMINGERROR, "executemany() can only execute DML statements.", line);
        return;
    }
    bool ok = !(c->conn->implicit && dml && sqlite3_get_autocommit(db)) || tt_sq_exec(db, c->conn->begin, line);
    tt_sq_in in;
    tt_sq_open_in(&in, params, many);
    c->rowcount = dml ? 0 : -1;
    for (int64_t r = 0; ok && r < in.rows; r++) ok = tt_sq_once(c, st, &in, dml, line);
    sqlite3_finalize(st);
    if (!ok) tt_sq_free_rows(c);
    if (!ok || many) return;
    c->rowid = sqlite3_last_insert_rowid(db);
    c->has_rowid = true;
}

static void tt_sqlite_script(tt_sqlite *h, tt_str *script, int line) {
    tt_sq_cursor *c = tt_sq_cursor_of(h);
    char *text = tt_text_cstr(script, line);
    if (text == NULL || !tt_sq_usable(c, line)) {
        tt_free(text);
        return;
    }
    tt_sq_free_rows(c);
    c->rowcount = -1;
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

static bool tt_sq_columns(tt_sq_cursor *c, int64_t want, int line) {
    if (c->ncols == want) return true;
    tt_raise_said(TT_SQ_DATAERROR, line, "the query returns %lld columns, but the row type has %lld", (long long)c->ncols, (long long)want);
    return false;
}

static const char *tt_sq_kind_name(int kind) {
    static const char *const names[] = {"", "int", "float", "str", "bytes", "None"};
    return names[kind];
}

static bool tt_sq_expect(tt_sq_cursor *c, int64_t row, int64_t col, int mask, const char *want, int line) {
    int kind = c->cells[row * c->ncols + col].kind;
    if (mask & (1 << kind)) return true;
    tt_raise_said(TT_SQ_DATAERROR, line, "column %lld (%s) holds %s, but the row type says %s", (long long)col, c->names[col], tt_sq_kind_name(kind), want);
    return false;
}

static bool tt_sq_null(tt_sq_cell *cell) { return cell->kind == TT_SQ_NULL; }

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
