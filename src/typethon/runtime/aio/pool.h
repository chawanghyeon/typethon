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

static void *tt_pool_worker(void *unused) {
    pthread_mutex_lock(&tt_pool_lock);
    for (;;) {
        while (tt_pool_held || (!tt_jobs_sent.head && !tt_pool_quit)) {
            tt_pool_waiting++;
            pthread_cond_wait(&tt_pool_work, &tt_pool_lock);
            tt_pool_waiting--;
        }
        tt_job *job = tt_job_get(&tt_jobs_sent);
        if (!job) break;
        tt_pool_busy++;
        pthread_mutex_unlock(&tt_pool_lock);
        tt_job_look(job);
        pthread_mutex_lock(&tt_pool_lock);
        tt_pool_busy--;
        if (job->left) tt_job_free(job);
        else tt_job_put(&tt_jobs_done, job);
        pthread_cond_broadcast(&tt_pool_idle);
        tt_wake_poke();
    }
    pthread_mutex_unlock(&tt_pool_lock);
    return NULL;
}

static void tt_pool_still(bool still) {
    if (still) pthread_mutex_lock(&tt_pool_lock);
    tt_pool_held = still;
    while (still && tt_pool_busy) pthread_cond_wait(&tt_pool_idle, &tt_pool_lock);
    if (still) return;
    pthread_cond_broadcast(&tt_pool_work);
    pthread_mutex_unlock(&tt_pool_lock);
}

static bool tt_pool_grown(void) {
    pthread_mutex_lock(&tt_pool_lock);
    bool grow = tt_pool_waiting == 0 && tt_pool_count < TT_POOL_SIZE;
    pthread_mutex_unlock(&tt_pool_lock);
    int rc = grow ? pthread_create(&tt_pool_threads[tt_pool_count], NULL, tt_pool_worker, NULL) : 0;
    if (rc == 0 && grow) tt_pool_count++;
    if (rc != 0 && tt_pool_count == 0) tt_loop_oserror(rc);
    tt_outside_still = tt_pool_still;
    return tt_pool_count > 0;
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
    if (!tt_pool_grown()) return false;
    job->task = task;
    tt_jobs_out++;
    pthread_mutex_lock(&tt_pool_lock);
    tt_job_put(&tt_jobs_sent, job);
    pthread_cond_signal(&tt_pool_work);
    pthread_mutex_unlock(&tt_pool_lock);
    return true;
}

static void tt_job_leave(tt_job *job) {
    if (!job) return;
    pthread_mutex_lock(&tt_pool_lock);
    bool running = job->task && !tt_job_cut(&tt_jobs_sent, job) && !tt_job_cut(&tt_jobs_done, job);
    job->left = true;
    if (job->task) tt_jobs_out--;
    if (!running) tt_job_free(job);
    pthread_mutex_unlock(&tt_pool_lock);
}

static void tt_jobs_reap(void) {
    for (;;) {
        pthread_mutex_lock(&tt_pool_lock);
        tt_job *job = tt_job_get(&tt_jobs_done);
        pthread_mutex_unlock(&tt_pool_lock);
        if (!job) return;
        tt_task *task = job->task;
        job->task = NULL;
        tt_jobs_out--;
        tt_task_notify(task);
    }
}

static void tt_pool_stop(void) {
    pthread_mutex_lock(&tt_pool_lock);
    tt_pool_quit = true;
    pthread_cond_broadcast(&tt_pool_work);
    pthread_mutex_unlock(&tt_pool_lock);
    for (int i = 0; i < tt_pool_count; i++) pthread_join(tt_pool_threads[i], NULL);
    tt_pool_count = tt_pool_waiting = 0;
    tt_pool_quit = false;
    tt_outside_still = NULL;
}
