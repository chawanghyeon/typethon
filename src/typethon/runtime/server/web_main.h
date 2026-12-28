static int tt_web_usage(const char *program, const char *message) {
    fprintf(stderr, "Usage: %s [OPTIONS]\nTry '%s --help' for help.\n\nError: %s\n", program, program, message);
    return 2;
}

static int tt_web_help(const char *program, const tt_web_table *table) {
    printf("Usage: %s [OPTIONS]\n\nOptions:\n", program);
    printf("  --host TEXT       Bind socket to this host.");
    if (table->host) printf("  [default: %s]", table->host);
    printf("\n  --port INTEGER    Bind socket to this port.");
    if (table->port >= 0) printf("  [default: %d]", table->port);
    printf("\n  --access-log      Enable access log.\n  --no-access-log   Disable access log.\n");
    printf("  --timeout-graceful-shutdown INTEGER\n");
    printf("                    Maximum number of seconds to wait for graceful shutdown.\n");
    printf("  --help            Show this message and exit.\n");
    return 0;
}

static bool tt_web_flag(const char *arg, const char *name) {
    size_t n = strlen(name);
    return strncmp(arg, name, n) == 0 && (arg[n] == 0 || arg[n] == '=');
}

enum { TT_WEB_HOST, TT_WEB_PORT, TT_WEB_GRACEFUL, TT_WEB_VALUED };
static const char *const tt_web_valued[] = {"--host", "--port", "--timeout-graceful-shutdown"};

static int tt_web_chosen(const char *program, int option, const char *value, tt_web_table *table) {
    char message[300], *end;
    if (option == TT_WEB_HOST) {
        table->host = value;
        return -1;
    }
    long number = strtol(value, &end, 10), most = option == TT_WEB_PORT ? 65535 : INT32_MAX;
    if (*value == 0 || *end != 0 || (option == TT_WEB_PORT && number < 0) || number > most) {
        snprintf(message, sizeof message, "Invalid value for '%s': '%.100s' is not a valid integer.",
                 tt_web_valued[option], value);
        return tt_web_usage(program, message);
    }
    if (option == TT_WEB_PORT) table->port = (int)number;
    else tt_http_graceful = number < 0 ? 0 : number;
    return -1;
}

static int tt_web_option(int argc, char **argv, int *at, tt_web_table *table) {
    const char *arg = argv[*at];
    int option = 0;
    char message[300];
    while (option < TT_WEB_VALUED && !tt_web_flag(arg, tt_web_valued[option])) option++;
    if (strcmp(arg, "--no-access-log") == 0 || strcmp(arg, "--access-log") == 0) {
        table->access = strcmp(arg, "--access-log") == 0;
        return -1;
    }
    if (strcmp(arg, "--help") == 0) return tt_web_help(argv[0], table);
    if (option == TT_WEB_VALUED) {
        snprintf(message, sizeof message, arg[0] == '-' ? "No such option: %.200s" : "Got unexpected extra argument (%.200s)", arg);
        return tt_web_usage(argv[0], message);
    }
    const char *eq = strchr(arg, '='), *value = eq ? eq + 1 : *at + 1 < argc ? argv[++*at] : NULL;
    if (!value) {
        snprintf(message, sizeof message, "Option '%s' requires an argument.", tt_web_valued[option]);
        return tt_web_usage(argv[0], message);
    }
    return tt_web_chosen(argv[0], option, value, table);
}

static int tt_web_options(int argc, char **argv, tt_web_table *table) {
    int status = -1;
    for (int i = 1; i < argc && status < 0; i++) status = tt_web_option(argc, argv, &i, table);
    return status;
}

static int tt_web_run(tt_web_table *table, tt_app app) {
    tt_http_ready = tt_resumed = false;
    tt_web_table_used = table;
    tt_web_compile(table);
    tt_web_host = table->host;
    tt_http_access_log = table->access && table->info;
    tt_http_log_on = table->info;
    int status = tt_http_serve(table->host, table->port, app);
    tt_web_patterns_drop(table);
    return status;
}

static int tt_web_stopped(int status) {
    if (tt_stop_signal != SIGTERM) return status;
    tt_out_flush();
    signal(SIGTERM, SIG_DFL);
    raise(SIGTERM);
    return status;
}
