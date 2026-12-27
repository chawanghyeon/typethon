static void tt_job_put(tt_jobs *to, tt_job *job) {
    job->next = NULL;
    if (to->tail) to->tail->next = job;
    else to->head = job;
    to->tail = job;
}

static tt_job *tt_job_get(tt_jobs *from) {
    tt_job *job = from->head;
    if (job) from->head = job->next;
    if (!from->head) from->tail = NULL;
    return job;
}

static bool tt_job_cut(tt_jobs *from, tt_job *job) {
    tt_jobs kept = {NULL, NULL};
    bool found = false;
    for (tt_job *at = tt_job_get(from); at; at = tt_job_get(from)) {
        if (at == job) found = true;
        else tt_job_put(&kept, at);
    }
    *from = kept;
    return found;
}

static void tt_job_free(tt_job *job) {
    if (job->found) freeaddrinfo(job->found);
    free(job->host);
    free(job);
}

static void tt_job_look(tt_job *job) {
    struct addrinfo wanted = {.ai_family = AF_UNSPEC, .ai_socktype = SOCK_STREAM, .ai_flags = job->flags};
    job->code = getaddrinfo(job->host, job->service, &wanted, &job->found);
    if (job->code != 0) job->found = NULL;
}

static void *tt_pool_worker(void *given) {
    tt_pool *p = given;
    pthread_mutex_lock(&p->lock);
    for (;;) {
        while (p->held || (!p->sent.head && !p->quit)) {
            p->waiting++;
            pthread_cond_wait(&p->work, &p->lock);
            p->waiting--;
        }
        tt_job *job = tt_job_get(&p->sent);
        if (!job) break;
        p->busy++;
        pthread_mutex_unlock(&p->lock);
        tt_job_look(job);
        pthread_mutex_lock(&p->lock);
        p->busy--;
        if (job->left) tt_job_free(job);
        else tt_job_put(&p->done, job);
        pthread_cond_broadcast(&p->idle);
        tt_wake_poke(p->waker);
    }
    pthread_mutex_unlock(&p->lock);
    return NULL;
}

static void tt_pool_still(bool still) {
    tt_pool *p = &tt_lookups;
    if (still) pthread_mutex_lock(&p->lock);
    p->held = still;
    while (still && p->busy) TT_WAITED(pthread_cond_wait(&p->idle, &p->lock));
    if (still) return;
    pthread_cond_broadcast(&p->work);
    pthread_mutex_unlock(&p->lock);
}

static bool tt_pool_grown(void) {
    tt_pool *p = &tt_lookups;
    pthread_mutex_lock(&p->lock);
    bool grow = p->waiting == 0 && p->count < TT_POOL_SIZE;
    pthread_mutex_unlock(&p->lock);
    p->waker = &tt_wake;
    int rc = grow ? tt_thread_start(&p->threads[p->count], tt_pool_worker, p) : 0;
    if (rc == 0 && grow) p->count++;
    if (rc != 0 && p->count == 0) tt_loop_oserror(rc);
    tt_outside_still = tt_pool_still;
    return p->count > 0;
}

static tt_job *tt_job_new(const char *host, int64_t port, int flags) {
    tt_job *job = calloc(1, sizeof(tt_job));
    if (job && host) job->host = strdup(host);
    if (!job || (host && !job->host)) tt_out_of_memory();
    snprintf(job->service, sizeof job->service, "%lld", (long long)port);
    job->flags = flags;
    return job;
}

static bool tt_job_send(tt_job *job, tt_task *task) {
    tt_pool *p = &tt_lookups;
    if (!tt_loop_ready() || !tt_pool_grown()) return false;
    job->task = task;
    tt_jobs_out++;
    pthread_mutex_lock(&p->lock);
    tt_job_put(&p->sent, job);
    pthread_cond_signal(&p->work);
    pthread_mutex_unlock(&p->lock);
    return true;
}

static void tt_job_leave(tt_job *job) {
    tt_pool *p = &tt_lookups;
    if (!job) return;
    pthread_mutex_lock(&p->lock);
    bool running = job->task && !tt_job_cut(&p->sent, job) && !tt_job_cut(&p->done, job);
    job->left = true;
    if (job->task) tt_jobs_out--;
    if (!running) tt_job_free(job);
    pthread_mutex_unlock(&p->lock);
}

static void tt_jobs_reap(void) {
    tt_pool *p = &tt_lookups;
    for (;;) {
        pthread_mutex_lock(&p->lock);
        tt_job *job = tt_job_get(&p->done);
        pthread_mutex_unlock(&p->lock);
        if (!job) return;
        tt_task *task = job->task;
        job->task = NULL;
        tt_jobs_out--;
        tt_task_notify(task);
    }
}

static void tt_pool_stop(void) {
    tt_pool *p = &tt_lookups;
    pthread_mutex_lock(&p->lock);
    p->quit = true;
    pthread_cond_broadcast(&p->work);
    pthread_mutex_unlock(&p->lock);
    for (int i = 0; i < p->count; i++) TT_WAITED(pthread_join(p->threads[i], NULL));
    p->count = p->waiting = 0;
    p->quit = false;
    tt_outside_still = NULL;
}
