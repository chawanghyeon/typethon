typedef struct tt_syncobj tt_syncobj;

struct tt_syncobj {
    int32_t refs;
    int64_t slots[2];
    tt_wnode *head[2], *tail[2];
    char *items;
    int64_t esize, first, count, cap;
    void (*drop_item)(void *);
    tt_sleep deadline;
    tt_task *owner;
    tt_syncobj *outer;
    bool expired;
};

typedef struct {
    tt_syncobj *obj;
} tt_sync;

typedef struct {
    tt_wnode *node;
} tt_syncnode;

typedef struct {
    tt_wnode *node;
} tt_Asyncwait;

static void tt_sync_release(tt_syncobj *o) {
    if (--o->refs > 0) return;
    for (int64_t i = 0; i < o->count && o->drop_item; i++) {
        o->drop_item(o->items + ((o->first + i) % o->cap) * o->esize);
    }
    tt_free(o->items);
    tt_free(o);
}

static tt_sync tt_copy_sync(tt_sync *s) {
    if (s->obj) s->obj->refs++;
    return *s;
}

static void tt_drop_sync(tt_sync *s) {
    tt_syncobj *o = s->obj;
    s->obj = NULL;
    if (o) tt_sync_release(o);
}

static tt_sync tt_sync_new(int64_t a, int64_t b, int line) {
    tt_syncobj *o = tt_alloc(sizeof(tt_syncobj));
    *o = (tt_syncobj){.refs = 1, .slots = {a, b}};
    return (tt_sync){o};
}

static int64_t tt_sync_get(tt_sync *h, int64_t i, int line) { return h->obj->slots[i]; }

static void tt_sync_set(tt_sync *h, int64_t i, int64_t v, int line) { h->obj->slots[i] = v; }

static int64_t tt_sync_count(tt_sync *h, int line) { return h->obj->count; }

static void tt_wnode_unlink(tt_wnode *n) {
    tt_syncobj *o = n->owner;
    if (!o) return;
    if (n->prev) n->prev->next = n->next;
    else o->head[n->list] = n->next;
    if (n->next) n->next->prev = n->prev;
    else o->tail[n->list] = n->prev;
    n->prev = n->next = NULL;
    n->owner = NULL;
    tt_sync_release(o);
}

static void tt_wnode_release(tt_wnode *n) {
    if (--n->refs > 0) return;
    tt_wnode_unlink(n);
    tt_free(n);
}

static void tt_drop_syncnode(tt_syncnode *s) {
    tt_wnode *n = s->node;
    s->node = NULL;
    if (n) tt_wnode_release(n);
}

static void tt_wnode_wake(tt_wnode *n) {
    if (n->state != TT_WAIT_PENDING) return;
    n->state = TT_WAIT_DONE;
    if (n->task) tt_task_wake(n->task);
}

static tt_wnode *tt_wnode_pending(tt_wnode *n) {
    while (n && n->state != TT_WAIT_PENDING) n = n->next;
    return n;
}

static tt_syncnode tt_sync_waiter(tt_sync *h, int64_t list, int line) {
    tt_syncobj *o = h->obj;
    tt_wnode *n = tt_alloc(sizeof(tt_wnode));
    *n = (tt_wnode){.owner = o, .list = (int32_t)list, .refs = 1, .prev = o->tail[list]};
    if (o->tail[list]) o->tail[list]->next = n;
    else o->head[list] = n;
    o->tail[list] = n;
    o->refs++;
    return (tt_syncnode){n};
}

static tt_Asyncwait tt_sync_wait(tt_syncnode *s, int line) {
    s->node->refs++;
    return (tt_Asyncwait){s->node};
}

static void tt_wait_detach(tt_wnode *n) {
    if (n->task && n->task->wait == n) n->task->wait = NULL;
    n->task = NULL;
}

static bool tt_poll_Asyncwait(tt_Asyncwait *f, tt_task *task) {
    tt_wnode *n = f->node;
    if (n->state != TT_WAIT_PENDING) {
        tt_wait_detach(n);
        return true;
    }
    n->task = task;
    task->wait = n;
    return false;
}

static void tt_drop_Asyncwait(tt_Asyncwait *f) {
    tt_wnode *n = f->node;
    if (!n) return;
    f->node = NULL;
    if (n->state == TT_WAIT_PENDING) n->state = TT_WAIT_CANCELLED;
    tt_wait_detach(n);
    tt_wnode_release(n);
}

static int64_t tt_sync_state(tt_syncnode *s, int line) { return s->node->state; }

static void tt_sync_cancel(tt_syncnode *s, int line) {
    if (s->node->state == TT_WAIT_PENDING) s->node->state = TT_WAIT_CANCELLED;
}

static void tt_sync_remove(tt_syncnode *s, int line) { tt_wnode_unlink(s->node); }

static void tt_sync_wake_first(tt_sync *h, int64_t list, int line) {
    if (h->obj->head[list]) tt_wnode_wake(h->obj->head[list]);
}

static bool tt_sync_wake_next(tt_sync *h, int64_t list, int line) {
    tt_wnode *first = h->obj->head[list];
    tt_wnode *n = tt_wnode_pending(first);
    if (n) tt_wnode_wake(n);
    return n != NULL;
}

static void tt_sync_wake_some(tt_sync *h, int64_t list, int64_t limit, int line) {
    tt_wnode *n = tt_wnode_pending(h->obj->head[list]);
    for (int64_t woken = 0; n && woken < limit; woken++) {
        tt_wnode_wake(n);
        n = tt_wnode_pending(n->next);
    }
}

static void tt_sync_pop_wake(tt_sync *h, int64_t list, int line) {
    tt_syncobj *o = h->obj;
    while (o->head[list]) {
        tt_wnode *n = o->head[list];
        bool pending = n->state == TT_WAIT_PENDING;
        tt_wnode_unlink(n);
        if (!pending) continue;
        tt_wnode_wake(n);
        break;
    }
}

static int64_t tt_sync_waiting(tt_sync *h, int64_t list, int line) {
    int64_t found = 0;
    for (tt_wnode *n = h->obj->head[list]; n; n = n->next) found++;
    return found;
}

static int64_t tt_sync_live(tt_sync *h, int64_t list, int line) {
    int64_t found = 0;
    for (tt_wnode *n = h->obj->head[list]; n; n = n->next) found += n->state != TT_WAIT_CANCELLED;
    return found;
}

static void *tt_sync_slot(tt_syncobj *o, int64_t size, void (*drop)(void *)) {
    if (o->esize == 0) {
        o->esize = size;
        o->drop_item = drop;
    }
    if (o->count == o->cap) {
        int64_t more = tt_grown(o->cap, o->count + 1, 4);
        char *bigger = tt_alloc((size_t)tt_size(0, more, size));
        for (int64_t i = 0; i < o->count; i++) {
            memcpy(bigger + i * size, o->items + ((o->first + i) % o->cap) * size, (size_t)size);
        }
        tt_free(o->items);
        o->items = bigger;
        o->cap = more;
        o->first = 0;
    }
    o->count++;
    return o->items + ((o->first + o->count - 1) % o->cap) * size;
}

static void *tt_sync_take(tt_syncobj *o) {
    char *item = o->items + o->first * o->esize;
    o->first = (o->first + 1) % o->cap;
    o->count--;
    return item;
}

static void tt_limits_check(tt_task *task) {
    for (tt_syncobj *o = task->limits; o; o = o->outer) {
        if (o->expired || o->deadline.due == TT_PAUSED || !tt_sleep_poll(&o->deadline, task)) continue;
        o->expired = true;
        tt_task_cancel(task);
    }
}

static void tt_limit_leave(tt_syncobj *o) {
    if (!o->owner) return;
    tt_syncobj **at = &o->owner->limits;
    while (*at && *at != o) at = &(*at)->outer;
    if (*at) *at = o->outer;
    o->owner = NULL;
    o->outer = NULL;
    tt_sleep_cancel(&o->deadline);
    tt_sync_release(o);
}

static void tt_limit_start(tt_sync *h, double seconds, int line) {
    tt_syncobj *o = h->obj;
    tt_limits_hook = tt_limits_check;
    o->owner = tt_current;
    o->outer = tt_current->limits;
    tt_current->limits = o;
    o->expired = false;
    o->refs++;
    tt_sleep_start(&o->deadline, seconds);
    if (o->deadline.due != TT_PAUSED) tt_sleep_poll(&o->deadline, tt_current);
}

static void tt_limit_forever(tt_sync *h, int line) { tt_limit_start(h, NAN, line); }

static void tt_limit_end(tt_sync *h, int line) { tt_limit_leave(h->obj); }

static bool tt_limit_expired(tt_sync *h, int line) { return h->obj->expired; }

static bool tt_limit_converts(tt_sync *h, int line) {
    bool outside = false;
    for (tt_syncobj *up = h->obj->outer; up; up = up->outer) outside = outside || up->expired;
    return h->obj->expired && !outside;
}
