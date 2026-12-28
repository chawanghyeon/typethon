typedef struct {
    const tt_error *codes;
    int64_t len;
} tt_error_set;

typedef struct {
    tt_error_set errors;
    const tt_exception *kept;
    int64_t kept_len;
} tt_group_test;

static int64_t tt_group_marks;

#ifndef TT_USER_BASE_ONLY
#define TT_USER_BASE_ONLY(error) false
#endif

static bool tt_is_group(const tt_exception *e) {
    return e->error == TT_EXCEPTION_GROUP || e->error == TT_BASE_EXCEPTION_GROUP || e->parts_len;
}

static bool tt_only_base(tt_error error) {
    if (error == TT_CANCELLED_ERROR || error == TT_GENERATOR_EXIT) return true;
    if (error == TT_SYSTEM_EXIT || error == TT_KEYBOARD_INTERRUPT) return true;
    if (error == TT_BASE_EXCEPTION || error == TT_PYTHON_ERROR || error == TT_BASE_EXCEPTION_GROUP) return true;
    return TT_USER_BASE_ONLY(error);
}

static tt_exception *tt_group_room(int64_t n) {
    tt_exception *parts = malloc((size_t)n * sizeof *parts);
    if (!parts) tt_out_of_memory();
    return parts;
}

static void tt_group_mark(tt_exception *e) {
    if (!e->mark) e->mark = ++tt_group_marks;
    for (int64_t i = 0; i < e->parts_len; i++) tt_group_mark(&e->parts[i]);
}

static tt_exception tt_group_of(tt_str message, tt_exception *parts, int64_t len, int line) {
    tt_exception e = {.error = TT_EXCEPTION_GROUP, .line = line, .key = TT_GROUP_KEY};
    e.parts = parts;
    e.parts_len = len;
    for (int64_t i = 0; i < len; i++)
        if (tt_only_base(parts[i].error)) e.error = TT_BASE_EXCEPTION_GROUP;
    char count[64];
    int n = snprintf(count, sizeof count, " (%lld sub-exception%s)", (long long)len, len > 1 ? "s" : "");
    tt_keep(&e.key_str, message, line);
    char *text = malloc((size_t)message.len + (size_t)n + 1);
    if (!text) tt_out_of_memory();
    if (message.len) memcpy(text, message.ptr, (size_t)message.len);
    memcpy(text + message.len, count, (size_t)n);
    e.text = (tt_str){text, message.len + n, message.chars + n};
    tt_identify(&e);
    return e;
}

static tt_exception tt_group_made(
    bool base, const tt_str *message, const tt_exception *given, int64_t len, bool tuple, int line
) {
    if (!len) {
        tt_raise(TT_VALUE_ERROR, "second argument (exceptions) must be a non-empty sequence", line);
        return (tt_exception){0};
    }
    for (int64_t i = 0; !base && i < len; i++) {
        if (!tt_only_base(given[i].error)) continue;
        tt_raise(TT_TYPE_ERROR, "Cannot nest BaseExceptions in an ExceptionGroup", line);
        return (tt_exception){0};
    }
    tt_exception *parts = tt_group_room(len);
    for (int64_t i = 0; i < len; i++) tt_clone_into(&parts[i], &given[i]);
    tt_exception made = tt_group_of(*message, parts, len, line);
    made.key_int = tuple;
    return made;
}

static bool tt_group_holds(const tt_exception *e, int64_t mark) {
    if (!tt_is_group(e)) return e->mark == mark;
    int64_t i = 0;
    while (i < e->parts_len && !tt_group_holds(&e->parts[i], mark)) i++;
    return i < e->parts_len;
}

static bool tt_group_hit(const tt_exception *e, tt_group_test test) {
    for (int64_t i = 0; i < test.errors.len; i++)
        if (e->error == test.errors.codes[i] || TT_IS_ALSO(e, test.errors.codes[i])) return true;
    for (int64_t i = 0; !tt_is_group(e) && i < test.kept_len; i++)
        if (tt_group_holds(&test.kept[i], e->mark)) return true;
    return false;
}

static bool tt_group_part(const tt_exception *e, tt_group_test test, bool wanted, tt_exception *into) {
    bool hit = tt_group_hit(e, test);
    if (hit || !tt_is_group(e)) {
        if (hit == wanted) tt_clone_into(into, e);
        return hit == wanted;
    }
    tt_exception *parts = tt_group_room(e->parts_len);
    int64_t n = 0;
    for (int64_t i = 0; i < e->parts_len; i++)
        if (tt_group_part(&e->parts[i], test, wanted, &parts[n])) n++;
    if (!n) {
        free(parts);
        return false;
    }
    *into = tt_group_of(e->key_str, parts, n, e->line);
    tt_clone_links(into, e);
    into->given = tt_outside_kept(e->outside ? e->outside : e->given);
    into->suppress = true;
    into->origin = e->origin;
    return true;
}

static void tt_raise_moved(tt_exception e) {
    tt_drop_raised();
    tt_raised = e;
    tt_unwinding = true;
}

static tt_exception tt_group_open(const tt_exception *caught) {
    tt_exception state = {.error = TT_BASE_EXCEPTION_GROUP, .line = caught->line, .key = TT_GROUP_KEY};
    state.parts = tt_group_room(2);
    state.parts_len = 2;
    tt_clone_into(&state.parts[0], caught);
    tt_group_mark(&state.parts[0]);
    if (!state.parts[0].origin) state.parts[0].origin = ++tt_group_marks;
    tt_clone_into(&state.parts[1], &state.parts[0]);
    return state;
}

static void tt_group_take(tt_exception *state, tt_error_set errors, int line) {
    if (state->key_int) return;
    tt_exception *left = &state->parts[1];
    tt_exception match = {0}, rest = {0};
    tt_group_test test = {errors, NULL, 0};
    if (!tt_group_part(left, test, true, &match)) return;
    state->key_int = !tt_group_part(left, test, false, &rest);
    if (!state->key_int) {
        tt_drop_exception(left);
        *left = rest;
    }
    if (!tt_is_group(&match)) {
        tt_exception *only = tt_group_room(1);
        *only = match;
        match = tt_group_of(tt_no_str(), only, 1, line);
        match.key_int = 1;
    }
    tt_raise_moved(match);
}

static void tt_group_keep(tt_exception *state, const tt_exception *e) {
    tt_exception *grown = realloc(state->parts, (size_t)(state->parts_len + 1) * sizeof *grown);
    if (!grown) tt_out_of_memory();
    state->parts = grown;
    tt_clone_into(&grown[state->parts_len], e);
    state->parts_len++;
}

static bool tt_group_again(const tt_exception *e, const tt_exception *whole) {
    return tt_is_group(whole) && e->origin == whole->origin;
}

static void tt_group_close(tt_exception *state, int line) {
    const tt_exception *parts = state->parts, *whole = &parts[0];
    int64_t n = 0, again = 0;
    tt_exception *out = tt_group_room(state->parts_len), *same = tt_group_room(state->parts_len);
    for (int64_t i = 2; i < state->parts_len; i++) {
        if (!tt_group_again(&parts[i], whole)) {
            tt_clone_into(&out[n++], &parts[i]);
            continue;
        }
        if (parts[i].mark == whole->mark) whole = &parts[i];
        same[again++] = parts[i];
    }
    if (!state->key_int && tt_is_group(whole)) same[again++] = parts[1];
    else if (!state->key_int && !n) tt_clone_into(&out[n++], &parts[1]);
    tt_group_test test = {{NULL, 0}, same, again};
    if (again && tt_group_part(whole, test, true, &out[n])) n++;
    free(same);
    if (!n) {
        free(out);
        return;
    }
    tt_exception last = out[0];
    if (n > 1) last = tt_group_of(tt_no_str(), out, n, line);
    else free(out);
    tt_raise_moved(last);
}
