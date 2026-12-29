#define TT_TRACE_PARTS 15
#define TT_TRACE_ALIKE 3

typedef struct {
    const char *file, *function;
    int line;
} tt_site;

typedef struct {
    tt_text text;
    int depth;
    bool open;
} tt_sheet;

static tt_site tt_site_at(int32_t at);
static const char *tt_trace_class(tt_error error);

static void tt_sheet_indent(tt_sheet *p, int depth) {
    for (int i = 0; i < depth; i++) tt_text_put(&p->text, "  ", 2);
}

static void tt_sheet_put(tt_sheet *p, char edge, const char *said, size_t n) {
    while (n > 0) {
        const char *end = memchr(said, '\n', n);
        size_t line = end ? (size_t)(end - said) : n;
        if (p->depth) {
            tt_sheet_indent(p, p->depth);
            tt_text_byte(&p->text, edge);
            tt_text_byte(&p->text, ' ');
        }
        tt_text_put(&p->text, said, line);
        tt_text_byte(&p->text, '\n');
        line += end != NULL;
        said += line;
        n -= line;
    }
}

__attribute__((format(printf, 3, 4))) static void tt_sheet_say(tt_sheet *p, char edge, const char *format, ...) {
    tt_text line = {0};
    va_list args;
    va_start(args, format);
    tt_text_say(&line, format, args);
    va_end(args);
    tt_sheet_put(p, edge, line.ptr, line.len);
    tt_free(line.ptr);
}

static int32_t tt_trace_at(const tt_trace *t, int64_t i) {
    if (i < TT_TRACE_END) return t->first[i];
    return i < t->len - TT_TRACE_END ? -1 : t->last[i % TT_TRACE_END];
}

static void tt_sheet_calls(tt_sheet *p, const tt_trace *t) {
    for (int64_t i = t->len - 1, run; i >= 0; i -= run) {
        int32_t at = tt_trace_at(t, i);
        for (run = 1; run <= i && tt_trace_at(t, i - run) == at;) run++;
        if (at < 0) {
            tt_sheet_say(p, '|', "  [%lld more calls]", (long long)run);
            continue;
        }
        tt_site site = tt_site_at(at);
        int64_t shown = run < TT_TRACE_ALIKE ? run : TT_TRACE_ALIKE, more = run - shown;
        for (int64_t k = 0; k < shown; k++)
            tt_sheet_say(p, '|', "  File \"%s\", line %d, in %s", site.file, site.line, site.function);
        if (more) tt_sheet_say(p, '|', "  [Previous line repeated %lld more time%s]", (long long)more, more > 1 ? "s" : "");
    }
}

static void tt_sheet_error(tt_sheet *p, const tt_exception *e) {
    tt_text line = {0};
    const char *name = tt_trace_class(e->error);
    tt_text_put(&line, name, strlen(name));
    if (e->key != TT_NO_ARGS && e->text.len) {
        tt_text_put(&line, ": ", 2);
        tt_text_put(&line, e->text.ptr, (size_t)e->text.len);
    }
    tt_sheet_put(p, '|', line.ptr, line.len);
    tt_free(line.ptr);
    for (int64_t i = 0; i < e->notes_len; i++) tt_sheet_put(p, '|', e->notes[i].ptr, (size_t)e->notes[i].len);
}

static void tt_sheet_chain(tt_sheet *p, tt_exception *e);

static void tt_sheet_parts(tt_sheet *p, tt_exception *e) {
    int64_t shown = e->parts_len > TT_TRACE_PARTS ? TT_TRACE_PARTS + 1 : e->parts_len;
    for (int64_t i = 0; i < shown; i++) {
        bool rest = i == TT_TRACE_PARTS;
        p->open = p->open || i == shown - 1;
        tt_sheet_indent(p, p->depth);
        char head[64];
        int n = snprintf(head, sizeof head, rest ? "+---------------- ... ----------------\n"
                                                 : "+---------------- %lld ----------------\n", (long long)i + 1);
        tt_text_put(&p->text, i ? "  " : "+-", 2);
        tt_text_put(&p->text, head, (size_t)n);
        p->depth++;
        if (rest) tt_sheet_say(p, '|', "and %lld more exceptions", (long long)(e->parts_len - TT_TRACE_PARTS));
        else tt_sheet_chain(p, &e->parts[i]);
        if (i == shown - 1 && p->open) {
            tt_sheet_indent(p, p->depth);
            tt_text_put(&p->text, "+------------------------------------\n", 38);
            p->open = false;
        }
        p->depth--;
    }
}

static void tt_sheet_chain(tt_sheet *p, tt_exception *e) {
    tt_settle_text(e);
    tt_exception *before = e->cause ? e->cause : e->suppress ? NULL : e->context;
    if (before) {
        tt_sheet_chain(p, before);
        const char *link = e->cause ? "\nThe above exception was the direct cause of the following exception:\n\n"
                                    : "\nDuring handling of the above exception, another exception occurred:\n\n";
        tt_sheet_put(p, '|', link, strlen(link));
    }
    bool group = e->parts_len > 0, outer = group && !p->depth;
    if (outer) p->depth = 1;
    if (e->trace.len) {
        tt_sheet_say(p, outer ? '+' : '|', "%sTraceback (most recent call last):", group ? "Exception Group " : "");
        tt_sheet_calls(p, &e->trace);
    }
    tt_sheet_error(p, e);
    if (group) tt_sheet_parts(p, e);
    if (outer) p->depth = 0;
}

static tt_text tt_trace_text(tt_exception *e) {
    tt_sheet page = {0};
    tt_sheet_chain(&page, e);
    return page.text;
}

static void tt_trace_print(tt_exception *e) {
    tt_text text = tt_trace_text(e);
    tt_write_error(text.ptr, text.len);
    tt_free(text.ptr);
}

static bool tt_ends_quietly(void) { return tt_exits(tt_raised.error) || tt_raised.error == TT_KEYBOARD_INTERRUPT; }

static void tt_trace_raised(void) {
    if (!tt_unwinding || tt_ends_quietly()) return;
    tt_settle_raised();
    tt_trace_print(&tt_raised);
}

static void tt_end_raised(void) {
    if (tt_exits(tt_raised.error)) tt_system_exit();
    if (tt_raised.error == TT_KEYBOARD_INTERRUPT) tt_interrupt_exit();
    tt_panic_exit();
}

static void tt_report(void) {
    tt_out_flush();
    tt_settle_raised();
    tt_trace_raised();
    tt_unwinding = false;
    tt_end_raised();
}
