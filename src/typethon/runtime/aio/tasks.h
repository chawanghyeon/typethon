#include <fcntl.h>
#include <pthread.h>
#include <time.h>
#if defined(__APPLE__) || defined(__FreeBSD__) || defined(__NetBSD__) || defined(__OpenBSD__)
#include <sys/event.h>
#define TT_KQUEUE
#else
#include <sys/epoll.h>
#endif

#ifndef TT_OS_ERROR_KIND
#define TT_OS_ERROR_KIND TT_RUNTIME_ERROR
#endif
#define TT_POOL_SIZE 4
#define TT_NATIVE_EVENTS 128
#define TT_MAX_WAIT_NS ((int64_t)86400 * 1000000000)

enum { TT_TASK_READY, TT_TASK_WAITING, TT_TASK_DONE, TT_TASK_CANCELLED };
enum { TT_JOB_NEW, TT_JOB_QUEUED, TT_JOB_RUNNING, TT_JOB_FINISHED, TT_JOB_REAPED };

typedef struct tt_task tt_task;
typedef struct tt_wnode tt_wnode;
struct tt_syncobj;
enum { TT_WAIT_PENDING, TT_WAIT_DONE, TT_WAIT_CANCELLED };

struct tt_task {
    bool (*poll)(void *frame, tt_task *self);
    void (*drop)(void *frame);
    void *frame;
    tt_task *next;
    tt_task *waiters;
    int32_t state;
    int32_t regs;
    bool cancelling;
    bool failed;
    bool cooperative;
    bool started;
    bool ending;
    bool alarm;
    int32_t cancels;
    struct tt_gather *gathering;
    tt_task *joined;
    tt_wnode *wait;
    struct tt_deadline *deadlines;
    tt_task *wait_next, *wait_prev;
    tt_task *live_next, *live_prev;
    tt_exception error;
};

struct tt_wnode {
    tt_wnode *prev, *next;
    struct tt_syncobj *owner;
    tt_task *task;
    int32_t list, state, refs;
};

static void tt_task_interrupt_wait(tt_task *task) {
    if (task->wait && task->wait->state == TT_WAIT_PENDING) task->wait->state = TT_WAIT_CANCELLED;
}

typedef struct {
    int64_t due;
    bool armed;
    bool expired;
    bool entered;
    int32_t cancels;
    int64_t slot;
} tt_sleep;

typedef struct {
    tt_sleep deadline;
    bool expired;
} tt_timeout;

typedef struct {
    int64_t due;
    uint64_t seq;
    tt_task *task;
    tt_sleep *sleep;
} tt_timer;

typedef struct {
    tt_task *reader, *writer;
    uint32_t mask;
} tt_watch;

typedef struct tt_job tt_job;
struct tt_job {
    void (*fn)(void *);
    void *arg;
    tt_task *task;
    tt_job *next;
    tt_job *all_next;
    int32_t state;
    bool owned;
};

typedef struct tt_gather {
    tt_task **tasks;
    tt_task *callbacks;
    tt_task *waiter;
    tt_task *failed;
    int64_t count, pending;
    bool exceptions, cancelled;
} tt_gather;

typedef struct tt_deadline tt_deadline;
struct tt_deadline {
    tt_task alarm;
    tt_sleep timer;
    tt_task *owner;
    tt_deadline *outer;
    int32_t cancels;
    bool expired;
};

static tt_task *tt_ready_head, *tt_ready_tail, *tt_current, *tt_live_head, *tt_live_tail;
static int64_t tt_ready_len, tt_clock_base;
static bool tt_closing, tt_loop_active, tt_stop_soft;
static tt_timer *tt_timers;
static int64_t tt_timer_len, tt_timer_cap;
static uint64_t tt_timer_seq;
static tt_watch *tt_watches;
static int64_t tt_watch_cap;
static tt_task **tt_stops;
static int64_t tt_stop_len, tt_stop_cap;
static int tt_stop_count, tt_stop_signal, tt_poller = -1, tt_wake_pipe[2] = {-1, -1};
static tt_task *tt_main;
static volatile sig_atomic_t tt_signalled;
static struct sigaction tt_old_int, tt_old_term, tt_old_pipe;

static pthread_mutex_t tt_pool_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t tt_pool_work = PTHREAD_COND_INITIALIZER, tt_pool_idle = PTHREAD_COND_INITIALIZER;
static pthread_t tt_pool_threads[TT_POOL_SIZE];
static int tt_pool_count, tt_pool_waiting;
static bool tt_pool_quit;
static tt_job *tt_pool_head, *tt_pool_tail, *tt_jobs_done, *tt_jobs_all;

static void tt_loop_oserror(int code) {
    char text[160];
    snprintf(text, sizeof text, "[Errno %d] %s", code, strerror(code));
    tt_raise(TT_OS_ERROR_KIND, text, 0);
}

static int64_t tt_loop_now(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    int64_t ns = (int64_t)ts.tv_sec * 1000000000 + (int64_t)ts.tv_nsec;
    if (tt_clock_base == 0) tt_clock_base = ns - 1;
    return ns - tt_clock_base;
}

static void tt_ready_push(tt_task *task) {
    task->next = NULL;
    if (tt_ready_tail) tt_ready_tail->next = task;
    else tt_ready_head = task;
    tt_ready_tail = task;
    tt_ready_len++;
}

static tt_task *tt_ready_pop(void) {
    tt_task *task = tt_ready_head;
    tt_ready_head = task->next;
    if (!tt_ready_head) tt_ready_tail = NULL;
    task->next = NULL;
    tt_ready_len--;
    return task;
}

static void tt_ready_discard(tt_task *first, int64_t count) {
    if (!first) return;
    uintptr_t low = (uintptr_t)first, high = low + (uintptr_t)count * sizeof(tt_task);
    tt_task *prev = NULL, *at = tt_ready_head;
    while (at) {
        tt_task *after = at->next;
        uintptr_t where = (uintptr_t)at;
        if (where < low || where >= high) {
            prev = at;
        } else {
            if (prev) prev->next = after;
            else tt_ready_head = after;
            if (at == tt_ready_tail) tt_ready_tail = prev;
            at->next = NULL;
            tt_ready_len--;
        }
        at = after;
    }
}

static void tt_task_wake(tt_task *task) {
    if (task->state != TT_TASK_WAITING || tt_closing) return;
    task->state = TT_TASK_READY;
    tt_ready_push(task);
}

static void tt_task_notify(tt_task *task) {
    if (task->alarm) task->poll(task->frame, task);
    else tt_task_wake(task);
}

static void tt_live_add(tt_task *task) {
    task->live_next = NULL;
    task->live_prev = tt_live_tail;
    if (tt_live_tail) tt_live_tail->live_next = task;
    else tt_live_head = task;
    tt_live_tail = task;
}

static void tt_live_remove(tt_task *task) {
    if (!task->live_prev && tt_live_head != task) return;
    if (task->live_prev) task->live_prev->live_next = task->live_next;
    else tt_live_head = task->live_next;
    if (task->live_next) task->live_next->live_prev = task->live_prev;
    else tt_live_tail = task->live_prev;
    task->live_next = task->live_prev = NULL;
}

static void tt_task_spawn(tt_task *task) {
    *task = (tt_task){
        .poll = task->poll, .drop = task->drop, .frame = task->frame, .cooperative = task->cooperative};
    tt_live_add(task);
    if (!tt_closing) tt_ready_push(task);
}

static void tt_task_unjoin(tt_task *waiter) {
    tt_task *target = waiter->joined;
    if (!target) return;
    if (waiter->wait_prev) waiter->wait_prev->wait_next = waiter->wait_next;
    else target->waiters = waiter->wait_next;
    if (waiter->wait_next) waiter->wait_next->wait_prev = waiter->wait_prev;
    waiter->wait_next = waiter->wait_prev = NULL;
    waiter->joined = NULL;
}

static bool tt_task_finished(tt_task *task) {
    return task->state == TT_TASK_DONE || task->state == TT_TASK_CANCELLED;
}

static bool tt_task_join(tt_task *target, tt_task *waiter) {
    if (tt_task_finished(target)) return true;
    if (target == waiter) {
        tt_raise(TT_RUNTIME_ERROR, "Task cannot await on itself", 0);
        return true;
    }
    if (waiter->joined == target) return false;
    tt_task_unjoin(waiter);
    waiter->wait_next = target->waiters;
    if (target->waiters) target->waiters->wait_prev = waiter;
    target->waiters = waiter;
    waiter->joined = target;
    return false;
}

static void tt_wake_waiters(tt_task *task) {
    tt_task *waiter = task->waiters;
    while (waiter && waiter->wait_next) waiter = waiter->wait_next;
    while (waiter) {
        tt_task *newer = waiter->wait_prev;
        tt_task_unjoin(waiter);
        tt_task_wake(waiter);
        waiter = newer;
    }
}

static bool tt_timer_before(const tt_timer *a, const tt_timer *b) {
    return a->due != b->due ? a->due < b->due : a->seq < b->seq;
}

static void tt_timer_place(int64_t i, tt_timer timer) {
    tt_timers[i] = timer;
    if (timer.sleep) timer.sleep->slot = i + 1;
}

static void tt_timer_up(int64_t i) {
    tt_timer timer = tt_timers[i];
    while (i > 0) {
        int64_t parent = (i - 1) / 2;
        if (!tt_timer_before(&timer, &tt_timers[parent])) break;
        tt_timer_place(i, tt_timers[parent]);
        i = parent;
    }
    tt_timer_place(i, timer);
}

static void tt_timer_down(int64_t i) {
    tt_timer timer = tt_timers[i];
    for (;;) {
        int64_t child = 2 * i + 1;
        if (child >= tt_timer_len) break;
        if (child + 1 < tt_timer_len && tt_timer_before(&tt_timers[child + 1], &tt_timers[child])) child++;
        if (!tt_timer_before(&tt_timers[child], &timer)) break;
        tt_timer_place(i, tt_timers[child]);
        i = child;
    }
    tt_timer_place(i, timer);
}

static void tt_timer_remove(int64_t i) {
    tt_timer gone = tt_timers[i];
    tt_timer last = tt_timers[--tt_timer_len];
    if (gone.sleep) gone.sleep->slot = 0;
    if (i >= tt_timer_len) return;
    tt_timer_place(i, last);
    if (i > 0 && tt_timer_before(&last, &tt_timers[(i - 1) / 2])) tt_timer_up(i);
    else tt_timer_down(i);
}

static void tt_timer_add(tt_sleep *s, tt_task *task) {
    if (tt_timer_len == tt_timer_cap) {
        tt_timer_cap = tt_grown(tt_timer_cap, tt_timer_len + 1, 16);
        tt_timers = tt_realloc(tt_timers, (size_t)tt_size(0, tt_timer_cap, sizeof(tt_timer)));
    }
    tt_timers[tt_timer_len] = (tt_timer){s->due, tt_timer_seq++, task, s};
    tt_timer_up(tt_timer_len++);
    task->regs++;
}

static void tt_timer_fire(void) {
    tt_task *task = tt_timers[0].task;
    tt_timer_remove(0);
    task->regs--;
    tt_task_notify(task);
}

static void tt_timers_purge(tt_task *task) {
    int64_t kept = 0;
    for (int64_t i = 0; i < tt_timer_len; i++) {
        if (tt_timers[i].task != task) tt_timers[kept++] = tt_timers[i];
        else if (tt_timers[i].sleep) tt_timers[i].sleep->slot = 0;
    }
    tt_timer_len = kept;
    for (int64_t i = 0; i < kept; i++) tt_timer_place(i, tt_timers[i]);
    for (int64_t i = kept / 2 - 1; i >= 0; i--) tt_timer_down(i);
}

#define TT_PAUSED INT64_MIN
static bool tt_resumed;

static void tt_sleep_start(tt_sleep *s, double seconds) {
    *s = (tt_sleep){.due = isnan(seconds) ? TT_PAUSED : 0};
    if (!(seconds > 0)) return;
    double ns = seconds * 1e9;
    int64_t delay = ns >= 4e18 ? (int64_t)4e18 : ns < 1 ? 1 : (int64_t)ns;
    s->due = tt_loop_now() + delay;
}

static bool tt_sleep_poll(tt_sleep *s, tt_task *task) {
    if (s->due == TT_PAUSED) return tt_resumed;
    if (s->armed) return s->due == 0 || s->slot == 0;
    s->armed = true;
    if (s->due == 0) tt_task_wake(task);
    else tt_timer_add(s, task);
    return false;
}

static void tt_sleep_cancel(tt_sleep *s) {
    int64_t at = s->slot - 1;
    if (at >= 0 && at < tt_timer_len && tt_timers[at].sleep == s) {
        tt_timers[at].task->regs--;
        tt_timer_remove(at);
    }
    s->armed = false;
    s->slot = 0;
}

static void tt_timeout_start(tt_timeout *t, double seconds) {
    tt_sleep_start(&t->deadline, seconds);
    t->expired = false;
}

static bool tt_timeout_due(tt_timeout *t, tt_task *task) {
    if (tt_sleep_poll(&t->deadline, task)) t->expired = true;
    return t->expired;
}

static void tt_timeout_stop(tt_timeout *t) { tt_sleep_cancel(&t->deadline); }

static bool tt_task_cancel(tt_task *task);

static bool tt_timeout_wait(tt_timeout *t, tt_task *child, tt_task *waiter) {
    if (tt_task_join(child, waiter)) {
        tt_timeout_stop(t);
        return true;
    }
    if (tt_timeout_due(t, waiter)) tt_task_cancel(child);
    return false;
}

static void tt_watch_reserve(int fd) {
    if (fd < tt_watch_cap) return;
    int64_t old = tt_watch_cap;
    tt_watch_cap = tt_grown(old, (int64_t)fd + 1, 64);
    tt_watches = tt_realloc(tt_watches, (size_t)tt_size(0, tt_watch_cap, sizeof(tt_watch)));
    memset(tt_watches + old, 0, sizeof(tt_watch) * (size_t)(tt_watch_cap - old));
}

static void tt_fd_fire(int fd, bool write);

#ifdef TT_KQUEUE
static struct kevent tt_native[TT_NATIVE_EVENTS];

static bool tt_kq_open(void) {
    tt_poller = kqueue();
    return tt_poller >= 0;
}

static bool tt_kq_apply(int fd, int filter, int flags) {
    struct kevent change;
    EV_SET(&change, (uintptr_t)fd, filter, flags, 0, 0, NULL);
    return kevent(tt_poller, &change, 1, NULL, 0, NULL) >= 0;
}

static bool tt_kq_add_wake(void) { return tt_kq_apply(tt_wake_pipe[0], EVFILT_READ, EV_ADD); }

static bool tt_kq_watch(int fd, bool write) {
    return tt_kq_apply(fd, write ? EVFILT_WRITE : EVFILT_READ, EV_ADD | EV_ONESHOT);
}

static void tt_kq_unwatch(int fd, bool write) { tt_kq_apply(fd, write ? EVFILT_WRITE : EVFILT_READ, EV_DELETE); }

static int tt_kq_fd(int64_t i) { return (int)tt_native[i].ident; }

static int64_t tt_kq_wait(int64_t ns) {
    struct timespec limit = {(time_t)(ns / 1000000000), (long)(ns % 1000000000)};
    return kevent(tt_poller, NULL, 0, tt_native, TT_NATIVE_EVENTS, ns < 0 ? NULL : &limit);
}

static void tt_kq_dispatch(int64_t i) {
    int fd = tt_kq_fd(i);
    if (fd != tt_wake_pipe[0]) tt_fd_fire(fd, tt_native[i].filter == EVFILT_WRITE);
}

#define tt_poller_open tt_kq_open
#define tt_poller_add_wake tt_kq_add_wake
#define tt_poller_watch tt_kq_watch
#define tt_poller_unwatch tt_kq_unwatch
#define tt_native_fd tt_kq_fd
#define tt_poll_wait tt_kq_wait
#define tt_poll_dispatch tt_kq_dispatch
#else
static struct epoll_event tt_native[TT_NATIVE_EVENTS];

static uint32_t tt_ep_mask(int fd) {
    return (tt_watches[fd].reader ? (uint32_t)EPOLLIN : 0u) | (tt_watches[fd].writer ? (uint32_t)EPOLLOUT : 0u);
}

static bool tt_ep_open(void) {
    tt_poller = epoll_create1(EPOLL_CLOEXEC);
    return tt_poller >= 0;
}

static bool tt_ep_add_wake(void) {
    struct epoll_event ev = {.events = EPOLLIN, .data.fd = tt_wake_pipe[0]};
    return epoll_ctl(tt_poller, EPOLL_CTL_ADD, tt_wake_pipe[0], &ev) >= 0;
}

static bool tt_ep_apply(int fd, int op) {
    struct epoll_event ev = {.events = tt_ep_mask(fd), .data.fd = fd};
    return epoll_ctl(tt_poller, op, fd, &ev) >= 0;
}

static bool tt_ep_watch(int fd, bool write) {
    uint32_t want = tt_ep_mask(fd);
    if (tt_ep_apply(fd, tt_watches[fd].mask ? EPOLL_CTL_MOD : EPOLL_CTL_ADD)) {
        tt_watches[fd].mask = want;
        return true;
    }
    int again = errno == ENOENT ? EPOLL_CTL_ADD : errno == EEXIST ? EPOLL_CTL_MOD : 0;
    if (!again || !tt_ep_apply(fd, again)) return false;
    tt_watches[fd].mask = want;
    return true;
}

static void tt_ep_unwatch(int fd, bool write) {
    uint32_t want = tt_ep_mask(fd);
    if (want == tt_watches[fd].mask) return;
    tt_ep_apply(fd, want ? EPOLL_CTL_MOD : EPOLL_CTL_DEL);
    tt_watches[fd].mask = want;
}

static int tt_ep_fd(int64_t i) { return tt_native[i].data.fd; }

static int64_t tt_ep_wait(int64_t ns) {
    int ms = ns < 0 ? -1 : (int)((ns + 999999) / 1000000);
    return epoll_wait(tt_poller, tt_native, TT_NATIVE_EVENTS, ms);
}

static void tt_ep_dispatch(int64_t i) {
    int fd = tt_ep_fd(i);
    if (fd == tt_wake_pipe[0] || fd >= tt_watch_cap) return;
    uint32_t events = tt_native[i].events, broken = EPOLLERR | EPOLLHUP;
    if (events & (EPOLLIN | broken)) tt_fd_fire(fd, false);
    if (events & (EPOLLOUT | broken)) tt_fd_fire(fd, true);
    tt_ep_unwatch(fd, false);
}

#define tt_poller_open tt_ep_open
#define tt_poller_add_wake tt_ep_add_wake
#define tt_poller_watch tt_ep_watch
#define tt_poller_unwatch tt_ep_unwatch
#define tt_native_fd tt_ep_fd
#define tt_poll_wait tt_ep_wait
#define tt_poll_dispatch tt_ep_dispatch
#endif

static tt_task **tt_fd_slot(int fd, bool write) {
    if (fd < 0 || fd >= tt_watch_cap) return NULL;
    return write ? &tt_watches[fd].writer : &tt_watches[fd].reader;
}

static void tt_fd_fire(int fd, bool write) {
    tt_task **slot = tt_fd_slot(fd, write);
    if (!slot || !*slot) return;
    tt_task *task = *slot;
    *slot = NULL;
    task->regs--;
    tt_task_notify(task);
}

static bool tt_fd_wait(int fd, bool write, tt_task *task, bool probe) {
    if (fd < 0) {
        tt_loop_oserror(EBADF);
        return true;
    }
    if (fd < tt_watch_cap) {
        tt_task *held = *tt_fd_slot(fd, write);
        if (held == task) return false;
        if (held) {
            tt_raise(TT_RUNTIME_ERROR, "another task is already waiting on this file descriptor", 0);
            return true;
        }
    }
    struct pollfd now = {.fd = fd, .events = (short)(write ? POLLOUT : POLLIN)};
    int found = probe ? poll(&now, 1, 0) : 0;
    while (found < 0 && errno == EINTR) found = poll(&now, 1, 0);
    if (found != 0) {
        if (found < 0) tt_loop_oserror(errno);
        return true;
    }
    tt_watch_reserve(fd);
    tt_task **slot = tt_fd_slot(fd, write);
    *slot = task;
    if (!tt_poller_watch(fd, write)) {
        int code = errno;
        *slot = NULL;
        tt_loop_oserror(code);
        return true;
    }
    task->regs++;
    return false;
}

static bool tt_fd_ready(int fd, bool write, tt_task *task) { return tt_fd_wait(fd, write, task, true); }

static void tt_fd_cancel(int fd, bool write, tt_task *task) {
    tt_task **slot = tt_fd_slot(fd, write);
    if (!slot || *slot != task) return;
    *slot = NULL;
    task->regs--;
    tt_poller_unwatch(fd, write);
}

static void tt_watches_purge(tt_task *task) {
    for (int64_t fd = 0; fd < tt_watch_cap; fd++) {
        bool reads = tt_watches[fd].reader == task, writes = tt_watches[fd].writer == task;
        if (reads) tt_watches[fd].reader = NULL;
        if (writes) tt_watches[fd].writer = NULL;
        if (reads) tt_poller_unwatch((int)fd, false);
        if (writes) tt_poller_unwatch((int)fd, true);
    }
}

static bool tt_stop_wait(tt_task *task) {
    if (tt_stop_count > 0) return true;
    for (int64_t k = 0; k < tt_stop_len; k++) {
        if (tt_stops[k] == task) return false;
    }
    if (tt_stop_len == tt_stop_cap) {
        tt_stop_cap = tt_grown(tt_stop_cap, tt_stop_len + 1, 4);
        tt_stops = tt_realloc(tt_stops, (size_t)tt_size(0, tt_stop_cap, sizeof(tt_task *)));
    }
    tt_stops[tt_stop_len++] = task;
    task->regs++;
    return false;
}

static void tt_stop_request(void) {
    tt_stop_count++;
    if (tt_stop_count == 1 && tt_main && tt_main->cooperative && !tt_task_cancel(tt_main)) tt_stop_count++;
    for (int64_t at = 0; at < tt_stop_len; at++) {
        tt_stops[at]->regs--;
        tt_task_wake(tt_stops[at]);
    }
    tt_stop_len = 0;
    if (tt_stop_soft && tt_main) tt_task_wake(tt_main);
}

static void tt_stop_received(int sig) {
    tt_stop_signal = sig;
    if (tt_stop_soft && tt_stop_count > 0 && sig != SIGINT) return;
    tt_stop_request();
}

static bool tt_stop_hard(void) { return tt_stop_count >= (tt_stop_soft ? 3 : 2); }

static void tt_loop_stop(void) { tt_stop_request(); }

static bool tt_loop_stopping(void) { return tt_stop_count > 0; }

static int tt_loop_signal(void) { return tt_stop_signal; }

static void tt_stops_purge(tt_task *task) {
    int64_t kept = 0;
    for (int64_t i = 0; i < tt_stop_len; i++) {
        if (tt_stops[i] != task) tt_stops[kept++] = tt_stops[i];
    }
    tt_stop_len = kept;
}

static void tt_task_purge(tt_task *task) {
    if (task->regs == 0) return;
    tt_timers_purge(task);
    tt_watches_purge(task);
    tt_stops_purge(task);
    task->regs = 0;
}

static void tt_wake_poke(void) {
    char byte = 1;
    ssize_t written = write(tt_wake_pipe[1], &byte, 1);
    (void)written;
}
