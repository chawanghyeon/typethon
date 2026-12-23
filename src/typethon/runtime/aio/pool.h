static void *tt_pool_worker(void *unused) {
    pthread_mutex_lock(&tt_pool_lock);
    for (;;) {
        while (!tt_pool_head && !tt_pool_quit) {
            tt_pool_waiting++;
            pthread_cond_wait(&tt_pool_work, &tt_pool_lock);
            tt_pool_waiting--;
        }
        tt_job *job = tt_pool_head;
        if (!job) break;
        tt_pool_head = job->next;
        if (!tt_pool_head) tt_pool_tail = NULL;
        job->state = TT_JOB_RUNNING;
        pthread_mutex_unlock(&tt_pool_lock);
        job->fn(job->arg);
        pthread_mutex_lock(&tt_pool_lock);
        job->state = TT_JOB_FINISHED;
        job->next = tt_jobs_done;
        tt_jobs_done = job;
        pthread_cond_broadcast(&tt_pool_idle);
        tt_wake_poke();
    }
    pthread_mutex_unlock(&tt_pool_lock);
    return NULL;
}

static bool tt_pool_submit(tt_job *job, void (*fn)(void *), void *arg, tt_task *task) {
    pthread_mutex_lock(&tt_pool_lock);
    bool grow = tt_pool_waiting == 0 && tt_pool_count < TT_POOL_SIZE;
    pthread_mutex_unlock(&tt_pool_lock);
    int rc = grow ? pthread_create(&tt_pool_threads[tt_pool_count], NULL, tt_pool_worker, NULL) : 0;
    if (rc == 0 && grow) tt_pool_count++;
    if (rc != 0 && tt_pool_count == 0) {
        tt_loop_oserror(rc);
        return false;
    }
    *job = (tt_job){.fn = fn, .arg = arg, .task = task, .state = TT_JOB_QUEUED, .owned = job->owned};
    job->all_next = tt_jobs_all;
    tt_jobs_all = job;
    pthread_mutex_lock(&tt_pool_lock);
    if (tt_pool_tail) tt_pool_tail->next = job;
    else tt_pool_head = job;
    tt_pool_tail = job;
    pthread_cond_signal(&tt_pool_work);
    pthread_mutex_unlock(&tt_pool_lock);
    return true;
}

static void tt_block_on_thread(void (*fn)(void *), void *arg, tt_task *task) {
    tt_job *job = tt_alloc(sizeof(tt_job));
    *job = (tt_job){.owned = true};
    if (!tt_pool_submit(job, fn, arg, task)) tt_free(job);
}

static bool tt_job_poll(tt_job *job, void (*fn)(void *), void *arg, tt_task *task) {
    if (job->state == TT_JOB_NEW) return !tt_pool_submit(job, fn, arg, task);
    return job->state == TT_JOB_REAPED;
}

static void tt_job_cut(tt_job **head, tt_task *task) {
    while (*head) {
        if ((*head)->task == task) *head = (*head)->next;
        else head = &(*head)->next;
    }
}

static bool tt_jobs_running(tt_task *task) {
    for (tt_job *job = tt_jobs_all; job; job = job->all_next) {
        if (job->task == task && job->state == TT_JOB_RUNNING) return true;
    }
    return false;
}

static void tt_jobs_forget(tt_task *task) {
    if (!tt_jobs_all) return;
    pthread_mutex_lock(&tt_pool_lock);
    tt_job_cut(&tt_pool_head, task);
    tt_pool_tail = tt_pool_head;
    while (tt_pool_tail && tt_pool_tail->next) tt_pool_tail = tt_pool_tail->next;
    while (tt_jobs_running(task)) pthread_cond_wait(&tt_pool_idle, &tt_pool_lock);
    tt_job_cut(&tt_jobs_done, task);
    pthread_mutex_unlock(&tt_pool_lock);
    tt_job **link = &tt_jobs_all;
    while (*link) {
        tt_job *job = *link;
        if (job->task != task) {
            link = &job->all_next;
            continue;
        }
        *link = job->all_next;
        if (job->owned) tt_free(job);
    }
}

static void tt_jobs_reap(void) {
    pthread_mutex_lock(&tt_pool_lock);
    tt_job *finished = tt_jobs_done;
    tt_jobs_done = NULL;
    pthread_mutex_unlock(&tt_pool_lock);
    tt_job *fifo = NULL;
    while (finished) {
        tt_job *after = finished->next;
        finished->next = fifo;
        fifo = finished;
        finished = after;
    }
    while (fifo) {
        tt_job *job = fifo;
        fifo = job->next;
        tt_task *task = job->task;
        tt_job **link = &tt_jobs_all;
        while (*link != job) link = &(*link)->all_next;
        *link = job->all_next;
        job->state = TT_JOB_REAPED;
        if (job->owned) tt_free(job);
        if (task) tt_task_notify(task);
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
}
