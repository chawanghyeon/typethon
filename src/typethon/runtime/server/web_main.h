static int tt_web_usage(const char *program, const char *message) {
    fprintf(stderr, "Usage: %s [OPTIONS]\nTry '%s --help' for help.\n\nError: %s\n", program, program, message);
    return 2;
}

static int tt_web_help(const char *program, const tt_web_table *table) {
    printf("Usage: %s [OPTIONS]\n\nOptions:\n", program);
    printf("  --host TEXT       Bind socket to this host.  [default: %s]\n", table->host);
    printf("  --port INTEGER    Bind socket to this port.  [default: %d]\n", table->port);
    printf("  --access-log      Enable access log.\n  --no-access-log   Disable access log.\n");
    printf("  --help            Show this message and exit.\n");
    return 0;
}

static bool tt_web_flag(const char *arg, const char *name) {
    size_t n = strlen(name);
    return strncmp(arg, name, n) == 0 && (arg[n] == 0 || arg[n] == '=');
}

static int tt_web_option(int argc, char **argv, int *at, tt_web_table *table) {
    const char *arg = argv[*at];
    bool host = tt_web_flag(arg, "--host"), port = tt_web_flag(arg, "--port");
    char message[300];
    if (strcmp(arg, "--no-access-log") == 0 || strcmp(arg, "--access-log") == 0) {
        table->access = strcmp(arg, "--access-log") == 0;
        return -1;
    }
    if (strcmp(arg, "--help") == 0) return tt_web_help(argv[0], table);
    if (!host && !port) {
        snprintf(message, sizeof message, arg[0] == '-' ? "No such option: %.200s" : "Got unexpected extra argument (%.200s)", arg);
        return tt_web_usage(argv[0], message);
    }
    const char *eq = strchr(arg, '='), *value = eq ? eq + 1 : *at + 1 < argc ? argv[++*at] : NULL;
    if (!value) {
        snprintf(message, sizeof message, "Option '%.6s' requires an argument.", arg);
        return tt_web_usage(argv[0], message);
    }
    if (host) {
        table->host = value;
        return -1;
    }
    char *end;
    long number = strtol(value, &end, 10);
    if (*value == 0 || *end != 0 || number < 0 || number > 65535) {
        snprintf(message, sizeof message, "Invalid value for '--port': '%.100s' is not a valid integer.", value);
        return tt_web_usage(argv[0], message);
    }
    table->port = (int)number;
    return -1;
}

static int tt_web_options(int argc, char **argv, tt_web_table *table) {
    int status = -1;
    for (int i = 1; i < argc && status < 0; i++) status = tt_web_option(argc, argv, &i, table);
    return status;
}

static int tt_web_run(tt_web_table *table, tt_app app) {
    tt_web_table_used = table;
    tt_web_compile(table);
    tt_web_host = table->host;
    tt_http_access_log = table->access && table->info;
    tt_http_log_on = table->info;
    int status = tt_http_serve(table->host, table->port, app);
    tt_web_patterns_drop(table);
    return status;
}
