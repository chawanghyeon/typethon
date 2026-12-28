typedef struct tt_taskgroup tt_taskgroup;
typedef struct tt_member tt_member;

struct tt_member {
    tt_task callback;
    tt_Task job;
    tt_taskgroup *group;
    tt_member *prev, *next;
};

typedef struct {
    tt_member *head, *tail;
} tt_members;

struct tt_taskgroup {
    tt_syncobj *owner;
    tt_tie parent;
    tt_members live, failed, ended;
    int64_t count, errors;
    bool entered, exiting, aborting, cancels;
};

static void tt_members_add(tt_members *list, tt_member *m) {
    m->prev = list->tail;
    m->next = NULL;
    if (list->tail) list->tail->next = m;
    else list->head = m;
    list->tail = m;
}

static void tt_members_take(tt_members *list, tt_member *m) {
    if (m->prev) m->prev->next = m->next;
    else list->head = m->next;
    if (m->next) m->next->prev = m->prev;
    else list->tail = m->prev;
    m->prev = m->next = NULL;
}

static void tt_member_free(tt_member *m) {
    tt_task_unjoin(&m->callback);
    if (m->callback.state == TT_TASK_READY) tt_ready_discard(&m->callback, 1);
    tt_drop_Task(&m->job);
    tt_free(m);
}

static void tt_members_free(tt_members *list) {
    while (list->head) {
        tt_member *m = list->head;
        tt_members_take(list, m);
        tt_member_free(m);
    }
}

static void tt_taskgroup_drop(void *extra) {
    tt_taskgroup *g = extra;
    tt_tie_end(&g->parent);
    tt_members_free(&g->live);
    tt_members_free(&g->failed);
    tt_members_free(&g->ended);
    tt_free(g);
}

static tt_sync tt_taskgroup_new(int line) {
    tt_sync h = tt_sync_new(0, 0, line);
    tt_taskgroup *g = tt_alloc(sizeof(tt_taskgroup));
    *g = (tt_taskgroup){.owner = h.obj};
    h.obj->extra = g;
    h.obj->drop_extra = tt_taskgroup_drop;
    return h;
}

static void tt_taskgroup_refuse(tt_taskgroup *g, const char *why, int line) {
    char tasks[40] = "", errors[40] = "", text[200];
    if (g->count > 0) snprintf(tasks, sizeof tasks, " tasks=%lld", (long long)g->count);
    if (g->errors > 0) snprintf(errors, sizeof errors, " errors=%lld", (long long)g->errors);
    const char *state = g->aborting ? " cancelling" : g->entered ? " entered" : "";
    snprintf(text, sizeof text, "TaskGroup <TaskGroup%s%s%s> %s", tasks, errors, state, why);
    tt_raise(TT_RUNTIME_ERROR, text, line);
}

static void tt_taskgroup_stop(tt_taskgroup *g) {
    g->aborting = true;
    for (tt_member *m = g->live.head; m; m = m->next) tt_task_cancel(&m->job->task);
}

static bool tt_taskgroup_done(void *frame, tt_task *self) {
    tt_member *m = frame;
    tt_taskgroup *g = m->group;
    bool failed = m->job->task.failed;
    if (failed) tt_task_seen(&m->job->task);
    tt_members_take(&g->live, m);
    tt_members_add(failed ? &g->failed : &g->ended, m);
    g->count--;
    if (failed) g->errors++;
    if (g->count == 0) tt_sync_rouse(g->owner, 0);
    if (failed && !g->aborting && g->parent.task && !tt_task_finished(g->parent.task)) {
        tt_taskgroup_stop(g);
        g->cancels = true;
        tt_task_cancel(g->parent.task);
    }
    return true;
}

static void tt_taskgroup_enter(tt_sync *h, int line) {
    tt_taskgroup *g = h->obj->extra;
    if (g->entered) {
        tt_taskgroup_refuse(g, "has already been entered", line);
        return;
    }
    g->entered = true;
    tt_tie_start(&g->parent, tt_current);
}

static void tt_taskgroup_uncancel(tt_taskgroup *g) {
    if (g->cancels && g->parent.task) tt_uncancel(g->parent.task, 0);
    g->cancels = false;
}

static void tt_taskgroup_exit(tt_sync *h, int line) {
    tt_taskgroup *g = h->obj->extra;
    g->exiting = true;
    if (TT_PYTHON < 313) tt_taskgroup_uncancel(g);
}

static bool tt_taskgroup_abort(tt_sync *h, int line) {
    tt_taskgroup *g = h->obj->extra;
    if (g->aborting) return false;
    tt_taskgroup_stop(g);
    return true;
}

static void tt_taskgroup_leave(tt_sync *h, int line) {
    tt_taskgroup *g = h->obj->extra;
    if (TT_PYTHON >= 313) tt_taskgroup_uncancel(g);
    else if (g->cancels && g->parent.task) g->parent.task->leaked++;
    tt_tie_end(&g->parent);
}

static int64_t tt_taskgroup_count(tt_sync *h, int line) {
    tt_taskgroup *g = h->obj->extra;
    return g->count;
}

static int64_t tt_taskgroup_errors(tt_sync *h, int line) {
    tt_taskgroup *g = h->obj->extra;
    return g->errors;
}

static tt_exception tt_taskgroup_error(tt_sync *h, int line) {
    tt_taskgroup *g = h->obj->extra;
    tt_member *m = g->failed.head;
    tt_exception error = tt_copy_exception(&m->job->task.error);
    tt_members_take(&g->failed, m);
    g->errors--;
    tt_member_free(m);
    return error;
}

static const char *tt_taskgroup_closed(tt_taskgroup *g) {
    if (!g->entered) return "has not been entered";
    if (g->exiting && g->count == 0) return "is finished";
    return g->aborting ? "is shutting down" : NULL;
}

static tt_Task tt_taskgroup_hold(tt_sync *h, tt_Task job, int line) {
    tt_taskgroup *g = h->obj->extra;
    const char *closed = tt_taskgroup_closed(g);
    if (closed) {
        tt_task_cancel(&job->task);
        tt_drop_Task(&job);
        tt_taskgroup_refuse(g, closed, line);
        return NULL;
    }
    tt_members_free(&g->ended);
    tt_member *m = tt_alloc(sizeof(tt_member));
    *m = (tt_member){.job = tt_copy_Task(&job), .group = g};
    m->callback = (tt_task){.poll = tt_taskgroup_done, .frame = m, .state = TT_TASK_WAITING};
    tt_members_add(&g->live, m);
    g->count++;
    tt_task_join(&job->task, &m->callback);
    return job;
}
