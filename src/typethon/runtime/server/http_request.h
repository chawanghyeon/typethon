#include <arpa/inet.h>
#include <fcntl.h>
#include <netdb.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sys/socket.h>
#include <time.h>

typedef struct tt_ws tt_ws;

typedef struct {
    tt_bytes name, value;
} tt_header;

typedef struct {
    tt_str method, path, raw_path, query, version, client_host, scheme;
    int64_t client_port;
    tt_header *headers;
    int64_t header_count;
    tt_bytes body;
    bool cut;
    tt_ws *ws;
} tt_request;

typedef struct {
    int status;
    tt_header *headers;
    int64_t header_count;
    tt_bytes body;
} tt_response;

typedef tt_task *(*tt_app)(tt_request *request, tt_response *response);

enum {
    TT_HTTP_HEAD_MAX = 65536,
    TT_HTTP_HEADERS_MAX = 100,
    TT_HTTP_LINE_MAX = 1024,
    TT_HTTP_TRAILER_MAX = 8192,
    TT_HTTP_BACKLOG = 2048,
    TT_HTTP_CONNS_MAX = 10000,
    TT_HTTP_READ = 16384,
    TT_HTTP_TURN = 262144,
    TT_HTTP_COST = 4096,
    TT_HTTP_LOG_PIECE = 512
};

#ifndef _SC_PHYS_PAGES
#define _SC_PHYS_PAGES 200
#endif
#define TT_HTTP_IDLE_NS 5000000000LL
#define TT_HTTP_STALL_NS 30000000000LL
#define TT_HTTP_LINGER_NS 2000000000LL
#define TT_HTTP_BYTE_NS 2000000LL
#define TT_HTTP_RARE_NS 1000000000LL

typedef enum { TT_HP_HEAD, TT_HP_LENGTH, TT_HP_SIZE, TT_HP_DATA, TT_HP_CRLF, TT_HP_TRAILER, TT_HP_READY } tt_hp;
enum { TT_PH_READ, TT_PH_APP, TT_PH_WRITE, TT_PH_LINGER, TT_PH_SOCKET };
enum { TT_CONN_STEP, TT_CONN_WAIT, TT_CONN_END };
enum { TT_SP_START, TT_SP_RUN, TT_SP_DRAIN, TT_SP_STOP, TT_SP_END };
enum { TT_ST_NONE, TT_ST_OPEN, TT_ST_DONE };
enum { TT_SB_NONE, TT_SB_EMPTY, TT_SB_LENGTH, TT_SB_CHUNKED, TT_SB_CLOSE };
enum { TT_STREAM_HOLD = 65536 };

typedef struct tt_hconn tt_hconn;

typedef struct {
    int state, body;
    int64_t left, ping_every, last, ping_due;
    bool gone, cancel_set, ping_on;
    tt_sleep ping;
    void *owner;
    void (*send_ping)(void *owner, tt_hconn *c);
} tt_stream;

struct tt_hconn {
    tt_task task;
    struct tt_hconn *prev, *next;
    int fd, phase, client_port, hosts;
    tt_hp hp;
    bool keep, started, http10, close_req, expect, has_cl, has_te, head_only, app_live, path_owned, idle, cut;
    char *in, *head;
    int64_t in_len, in_pos, in_cap, scan, remaining, trailer, lingered, head_cap, spent, cap, held;
    tt_text body, out;
    int64_t out_pos, req_cap, deadline;
    tt_request req;
    tt_response resp;
    tt_task *app;
    tt_str peer;
    tt_sleep timer;
    bool timer_on;
    tt_ws *ws;
    tt_stream st;
};

static void tt_stream_probe(tt_hconn *c);
static int tt_stream_wait(tt_hconn *c, tt_task *self);
static int tt_stream_finish(tt_hconn *c, bool raised);

typedef struct {
    bool (*upgrade)(tt_hconn *c);
    int (*poll)(tt_hconn *c, tt_task *self);
    void (*release)(tt_hconn *c);
    void (*end)(void);
} tt_http_upgrades;

static const tt_http_upgrades *tt_http_sockets;

typedef struct {
    int64_t count, after;
} tt_http_rare;

static struct {
    tt_app app;
    tt_task task, *hook;
    tt_hconn *active, *pool;
    const char *host;
    int port, listen_fd, phase, status;
    int64_t live, held, date_sec, head_sec;
    int head_status, head_len;
    bool hook_live, drain_logged, shutdown_logged, cut, forced;
    tt_sleep nap;
    tt_http_rare refused, unaccepted;
    char date[64], head[256];
} tt_srv;

static bool tt_http_access_log = true;
static bool tt_http_log_on = true;
static int64_t tt_http_max_body = (int64_t)1 << 28;
static int64_t tt_http_max_held;
static int64_t tt_http_max_conns = TT_HTTP_CONNS_MAX;
static int64_t tt_http_stall = TT_HTTP_STALL_NS;
static int64_t tt_http_graceful = -1;
static tt_text tt_http_unsent[3];
static const char *(*tt_http_class_name)(tt_error error);
static int64_t (*tt_http_body_cap)(tt_hconn *c);
static int tt_http_bound_port;
static tt_task *(*tt_http_lifespan)(void);
static bool tt_http_ready;

#define tt_http_info(...)                                      \
    do {                                                       \
        if (tt_http_log_on) tt_http_log("INFO", __VA_ARGS__); \
    } while (0)

static void tt_http_put(tt_text *t, const char *s) { tt_text_put(t, s, strlen(s)); }

static bool tt_http_tty(int fd) {
    static signed char known[3] = {-1, -1, -1};
    if (known[fd] < 0) known[fd] = isatty(fd) ? 1 : 0;
    return known[fd] == 1;
}

__attribute__((format(printf, 2, 3))) static void tt_http_putf(tt_text *t, const char *fmt, ...) {
    char buf[256];
    va_list args;
    va_start(args, fmt);
    int n = vsnprintf(buf, sizeof buf, fmt, args);
    va_end(args);
    if (n > 0) tt_text_put(t, buf, (size_t)n < sizeof buf ? (size_t)n : sizeof buf - 1);
}

static void tt_http_prefix(tt_text *t, const char *level, int fd) {
    static const char pad[] = "         ";
    bool color = tt_http_tty(fd);
    if (color) tt_http_putf(t, "\x1b[%dm", level[0] == 'E' ? 31 : level[0] == 'W' ? 33 : 32);
    tt_http_put(t, level);
    if (color) tt_http_put(t, "\x1b[0m");
    tt_http_put(t, ":");
    tt_text_put(t, pad, (size_t)(9 - (int)strlen(level)));
}

static size_t tt_http_push_log(int fd, const char *p, size_t n) {
    size_t done = 0;
    while (done < n) {
        struct pollfd sink = {.fd = fd, .events = POLLOUT};
        size_t piece = n - done < TT_HTTP_LOG_PIECE ? n - done : TT_HTTP_LOG_PIECE;
        int found = poll(&sink, 1, 0);
        if (found < 0 && errno == EINTR) continue;
        if (found <= 0) break;
        if (sink.revents & (POLLERR | POLLHUP)) return n;
        ssize_t written = write(fd, p + done, tt_io_most(piece));
        if (written > 0) done += (size_t)written;
        else if (written < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) break;
        else if (written == 0 || errno != EINTR) return n;
    }
    return done;
}

static void tt_http_emit(int fd, tt_text *line) {
    tt_text *rest = &tt_http_unsent[fd];
    if (fd == 1 && tt_out_len > 0) tt_out_flush();
    size_t sent = rest->len > 0 ? tt_http_push_log(fd, rest->ptr, rest->len) : 0;
    if (sent < rest->len) {
        rest->len -= sent;
        memmove(rest->ptr, rest->ptr + sent, rest->len);
    } else {
        rest->len = 0;
        sent = tt_http_push_log(fd, line->ptr, line->len);
        if (sent > 0 && sent < line->len) tt_text_put(rest, line->ptr + sent, line->len - sent);
    }
    tt_free(line->ptr);
}

static void tt_http_forget_logs(void) {
    for (int fd = 1; fd < 3; fd++) {
        tt_text *rest = &tt_http_unsent[fd];
        if (rest->len > 0) tt_http_push_log(fd, rest->ptr, rest->len);
        tt_free(rest->ptr);
        *rest = (tt_text){0};
    }
}

__attribute__((format(printf, 2, 3))) static void tt_http_log(const char *level, const char *fmt, ...) {
    tt_text line = {0};
    char body[480];
    va_list args;
    tt_http_prefix(&line, level, 2);
    va_start(args, fmt);
    int n = vsnprintf(body, sizeof body, fmt, args);
    va_end(args);
    if (n > 0) tt_text_put(&line, body, (size_t)n < sizeof body ? (size_t)n : sizeof body - 1);
    tt_http_put(&line, "\n");
    tt_http_emit(2, &line);
}

static void tt_http_client(tt_text *t, const tt_request *r) {
    tt_text_put(t, r->client_host.ptr, (size_t)r->client_host.len);
    tt_http_putf(t, ":%lld - \"", (long long)r->client_port);
}

static int64_t tt_http_rarely(tt_http_rare *event) {
    int64_t now = tt_loop_now(), count = ++event->count;
    if (now < event->after) return 0;
    *event = (tt_http_rare){.after = now + TT_HTTP_RARE_NS};
    return count;
}

static void tt_http_report(const tt_exception *e) {
    tt_text line = {0};
    tt_http_prefix(&line, "ERROR", 2);
    tt_http_put(&line, "Exception in ASGI application: ");
    tt_http_put(&line, tt_http_class_name ? tt_http_class_name(e->error) : "Exception");
    if (e->text.len > 0) {
        tt_http_put(&line, ": ");
        tt_text_put(&line, e->text.ptr, (size_t)e->text.len);
    }
    if (e->line > 0) tt_http_putf(&line, " (line %d)", e->line);
    tt_http_put(&line, "\n");
    tt_http_emit(2, &line);
}

static void tt_http_report_copy(tt_exception *e) {
    tt_exception copy = tt_copy_exception(e);
    tt_settle_text(&copy);
    tt_http_report(&copy);
    tt_drop_exception(&copy);
}

static void tt_http_report_raised(void) {
    if (!tt_unwinding) return;
    tt_settle_raised();
    tt_http_report(&tt_raised);
    tt_drop_raised();
}

static const char *tt_http_phrase(int status) {
    static const struct {
        int code;
        const char *text;
    } table[] = {
        {100, "Continue"}, {101, "Switching Protocols"}, {102, "Processing"}, {103, "Early Hints"}, {200, "OK"},
        {201, "Created"}, {202, "Accepted"}, {203, "Non-Authoritative Information"}, {204, "No Content"},
        {205, "Reset Content"}, {206, "Partial Content"}, {207, "Multi-Status"}, {208, "Already Reported"},
        {226, "IM Used"}, {300, "Multiple Choices"}, {301, "Moved Permanently"}, {302, "Found"}, {303, "See Other"},
        {304, "Not Modified"}, {305, "Use Proxy"}, {307, "Temporary Redirect"}, {308, "Permanent Redirect"},
        {400, "Bad Request"}, {401, "Unauthorized"}, {402, "Payment Required"}, {403, "Forbidden"},
        {404, "Not Found"}, {405, "Method Not Allowed"}, {406, "Not Acceptable"},
        {407, "Proxy Authentication Required"}, {408, "Request Timeout"}, {409, "Conflict"}, {410, "Gone"},
        {411, "Length Required"}, {412, "Precondition Failed"}, {413, "Request Entity Too Large"},
        {414, "Request-URI Too Long"}, {415, "Unsupported Media Type"}, {416, "Requested Range Not Satisfiable"},
        {417, "Expectation Failed"}, {418, "I'm a Teapot"}, {421, "Misdirected Request"},
        {422, "Unprocessable Entity"}, {423, "Locked"}, {424, "Failed Dependency"}, {425, "Too Early"},
        {426, "Upgrade Required"}, {428, "Precondition Required"}, {429, "Too Many Requests"},
        {431, "Request Header Fields Too Large"}, {451, "Unavailable For Legal Reasons"},
        {500, "Internal Server Error"}, {501, "Not Implemented"}, {502, "Bad Gateway"}, {503, "Service Unavailable"},
        {504, "Gateway Timeout"}, {505, "HTTP Version Not Supported"}, {506, "Variant Also Negotiates"},
        {507, "Insufficient Storage"}, {508, "Loop Detected"}, {510, "Not Extended"},
        {511, "Network Authentication Required"},
    };
    for (size_t i = 0; i < sizeof table / sizeof table[0]; i++)
        if (table[i].code == status) return table[i].text;
    return "";
}

static int tt_http_time(char *out, size_t size, time_t at) {
    static const char days[] = "SunMonTueWedThuFriSat", months[] = "JanFebMarAprMayJunJulAugSepOctNovDec";
    struct tm t = {0};
    if (!gmtime_r(&at, &t)) return 0;
    return snprintf(out, size, "%.3s, %02d %.3s %04lld %02d:%02d:%02d GMT", days + t.tm_wday * 3, t.tm_mday,
                    months + t.tm_mon * 3, (long long)t.tm_year + 1900, t.tm_hour, t.tm_min, t.tm_sec);
}

static const char *tt_http_date(void) {
    time_t now = time(NULL);
    if ((int64_t)now == tt_srv.date_sec) return tt_srv.date;
    tt_http_time(tt_srv.date, sizeof tt_srv.date, now);
    tt_srv.date_sec = (int64_t)now;
    return tt_srv.date;
}

static void tt_http_status_line(tt_text *t, int status) {
    const char *date = tt_http_date();
    if (tt_srv.head_status != status || tt_srv.head_sec != tt_srv.date_sec) {
        tt_srv.head_len = snprintf(tt_srv.head, sizeof tt_srv.head, "HTTP/1.1 %d %s\r\ndate: %s\r\nserver: uvicorn\r\n",
                                   status, tt_http_phrase(status), date);
        tt_srv.head_status = status;
        tt_srv.head_sec = tt_srv.date_sec;
    }
    tt_text_put(t, tt_srv.head, (size_t)tt_srv.head_len);
}

static int64_t tt_http_eol(const char *b, int64_t i) {
    while (b[i] != '\r') i++;
    return i;
}

static bool tt_http_named(const tt_header *h, const char *name) { return tt_http_ieq(h->name.ptr, h->name.len, name); }

static bool tt_request_header(tt_request *r, const char *lower_name, tt_str *value) {
    int64_t n = (int64_t)strlen(lower_name), count = r->header_count;
    for (int64_t i = 0; i < count; i++) {
        tt_str *name = &r->headers[i].name;
        if (name->len != n || memcmp(name->ptr, lower_name, (size_t)n) != 0) continue;
        *value = r->headers[i].value;
        return true;
    }
    return false;
}

static void tt_response_named(tt_response *r, tt_str name, tt_bytes value) {
    int64_t cap = 8;
    while (cap < r->header_count) cap *= 2;
    if (r->headers == NULL || r->header_count == cap) {
        int64_t grown = r->headers == NULL ? 8 : cap * 2;
        r->headers = tt_realloc(r->headers, (size_t)tt_size(0, grown, (int64_t)sizeof(tt_header)));
    }
    r->headers[r->header_count++] = (tt_header){name, value};
}

static void tt_response_header(tt_response *r, const char *name, tt_bytes value) {
    tt_response_named(r, tt_fixed_str(name), value);
}

static void tt_http_headers_drop(tt_header *headers, int64_t count) {
    for (int64_t i = 0; i < count; i++) {
        tt_drop_bytes(&headers[i].name);
        tt_drop_bytes(&headers[i].value);
    }
    tt_free(headers);
}

static int64_t tt_http_limit_file(const char *root, const char *group, int len, bool old) {
    char path[8192], text[32], *end = text;
    const char *folder = old ? "/memory" : "", *name = old ? "memory.limit_in_bytes" : "memory.max";
    int n = snprintf(path, sizeof path, "%s/sys/fs/cgroup%s%.*s/%s", root, folder, len, group, name);
    FILE *f = n > 0 && n < (int)sizeof path ? fopen(path, "r") : NULL;
    if (!f) return INT64_MAX;
    long long limit = fgets(text, sizeof text, f) ? strtoll(text, &end, 10) : 0;
    fclose(f);
    return end != text && limit > 0 ? limit : INT64_MAX;
}

static int64_t tt_http_group_limit(const char *root, const char *group, bool old) {
    int64_t least = INT64_MAX;
    int len = (int)strcspn(group, "\n");
    for (;;) {
        int64_t limit = tt_http_limit_file(root, group, len, old);
        if (limit < least) least = limit;
        if (len == 0) return least;
        do len--;
        while (len > 0 && group[len] != '/');
    }
}

static int64_t tt_http_cgroup_limit(const char *root) {
    char line[4096];
    int64_t least = INT64_MAX;
    int n = snprintf(line, sizeof line, "%s/proc/self/cgroup", root);
    FILE *f = n > 0 && n < (int)sizeof line ? fopen(line, "r") : NULL;
    if (!f) return least;
    while (fgets(line, sizeof line, f)) {
        char *kinds = strchr(line, ':'), *group = kinds ? strchr(kinds + 1, ':') : NULL;
        if (!group) continue;
        bool unified = group == kinds + 1;
        if (!unified && !tt_http_has_token(kinds + 1, group - kinds - 1, "memory")) continue;
        int64_t limit = tt_http_group_limit(root, group + 1, !unified);
        if (limit < least) least = limit;
    }
    fclose(f);
    return least;
}

static int64_t tt_http_memory_share(void) {
    int64_t pages = sysconf(_SC_PHYS_PAGES), page = sysconf(_SC_PAGESIZE), limit = tt_http_cgroup_limit("");
    int64_t memory = pages > 0 && page > 0 ? pages * page : INT64_MAX;
    if (limit < memory) memory = limit;
    return memory < INT64_MAX ? memory / 4 : tt_http_max_body;
}

static bool tt_http_room(int64_t n) { return n <= tt_http_max_held - tt_srv.held; }

static void tt_http_hold(tt_hconn *c, int64_t held) {
    tt_srv.held += held - c->held;
    c->held = held;
}

static void tt_http_body_drop(tt_hconn *c) {
    tt_free(c->body.ptr);
    c->body = (tt_text){0};
    tt_http_hold(c, 0);
}

static void tt_http_req_drop(tt_hconn *c) {
    tt_request *r = &c->req;
    tt_header *headers = r->headers;
    if (c->path_owned) tt_drop_str(&r->path);
    tt_drop_bytes(&r->body);
    tt_http_hold(c, 0);
    *r = (tt_request){0};
    r->headers = headers;
    c->path_owned = false;
}

static void tt_http_resp_drop(tt_hconn *c) {
    tt_response *resp = &c->resp;
    tt_http_headers_drop(resp->headers, resp->header_count);
    tt_drop_bytes(&resp->body);
    *resp = (tt_response){0};
}

static void tt_http_req_start(tt_hconn *c) {
    c->hp = TT_HP_HEAD;
    c->http10 = c->close_req = c->expect = c->has_cl = c->has_te = c->head_only = false;
    c->remaining = c->trailer = 0;
    c->cap = tt_http_max_body;
    c->hosts = 0;
}

static void tt_http_add_header(tt_hconn *c, const char *name, int64_t nn, const char *v, int64_t vn) {
    tt_request *r = &c->req;
    if (r->header_count == c->req_cap) {
        c->req_cap = c->req_cap ? c->req_cap * 2 : 16;
        r->headers = tt_realloc(r->headers, (size_t)tt_size(0, c->req_cap, (int64_t)sizeof(tt_header)));
    }
    char *key = (char *)(uintptr_t)name;
    for (int64_t i = 0; i < nn; i++) key[i] = (char)tt_tolower((unsigned char)key[i]);
    r->headers[r->header_count++] = (tt_header){tt_str_view(key, nn), tt_str_view(v, vn)};
}

static int tt_http_semantic(tt_hconn *c, const char *name, int64_t nn, const char *v, int64_t vn) {
    if (tt_http_ieq(name, nn, "content-length")) {
        int64_t size = tt_http_digits(v, vn);
        if (c->has_cl || size < 0) return 400;
        c->has_cl = true;
        c->remaining = size;
    } else if (tt_http_ieq(name, nn, "transfer-encoding")) {
        if (c->has_te || !tt_http_ieq(v, vn, "chunked")) return 400;
        c->has_te = true;
    } else if (tt_http_ieq(name, nn, "connection")) {
        if (tt_http_has_token(v, vn, "close")) c->close_req = true;
    } else if (tt_http_ieq(name, nn, "expect")) {
        c->expect = tt_http_ieq(v, vn, "100-continue");
    } else if (tt_http_ieq(name, nn, "host") && ++c->hosts > 1) {
        return 400;
    }
    return 0;
}

static bool tt_http_absolute(const char *p, int64_t n) {
    return (n > 7 && tt_http_ieq(p, 7, "http://")) || (n > 8 && tt_http_ieq(p, 8, "https://"));
}

static int tt_http_target(tt_hconn *c, const char *p, int64_t n) {
    int64_t q = 0;
    for (int64_t i = 0; i < n; i++)
        if ((unsigned char)p[i] <= 0x20 || (unsigned char)p[i] >= 0x7F) return 400;
    if (p[0] != '/' && !tt_http_absolute(p, n)) return 400;
    while (q < n && p[q] != '?') q++;
    c->req.raw_path = tt_str_view(p, q);
    c->path_owned = !tt_url_plain(p, q, false);
    c->req.path = c->path_owned ? tt_url_decode(p, q, false) : c->req.raw_path;
    c->req.query = q < n ? tt_str_view(p + q + 1, n - q - 1) : tt_no_str();
    return 0;
}

static bool tt_http_method(const char *p, int64_t n) {
    static const char *const methods[] = {"GET", "HEAD", "POST", "PUT", "DELETE", "PATCH", "OPTIONS", "TRACE", "CONNECT"};
    for (size_t i = 0; i < sizeof methods / sizeof methods[0]; i++)
        if ((int64_t)strlen(methods[i]) == n && memcmp(p, methods[i], (size_t)n) == 0) return true;
    return false;
}

static int tt_http_request_line(tt_hconn *c, const char *b, int64_t s, int64_t eol) {
    int64_t m = s, t0, t1;
    while (m < eol && b[m] != ' ') m++;
    t0 = m + 1;
    t1 = t0;
    while (t1 < eol && b[t1] != ' ') t1++;
    if (m == s || t1 >= eol || t1 == t0 || eol - t1 != 9 || memcmp(b + t1 + 1, "HTTP/1.", 7) != 0) return 400;
    if ((b[eol - 1] != '0' && b[eol - 1] != '1') || !tt_http_method(b + s, m - s)) return 400;
    c->http10 = b[eol - 1] == '0';
    c->req.method = tt_str_view(b + s, m - s);
    c->req.version = tt_ascii_view(c->http10 ? "1.0" : "1.1", 3);
    c->head_only = tt_http_ieq(b + s, m - s, "head");
    return tt_http_target(c, b + t0, t1 - t0);
}

static int tt_http_head(tt_hconn *c, int64_t first, int64_t last) {
    int64_t start = 0, end = last - first;
    if (end > c->head_cap) {
        c->head_cap = tt_grown(c->head_cap, end, 1024);
        c->head = tt_realloc(c->head, (size_t)c->head_cap);
    }
    memcpy(c->head, c->in + first, (size_t)end);
    const char *b = c->head;
    int64_t eol = tt_http_eol(b, start);
    int status = tt_http_request_line(c, b, start, eol);
    for (int64_t line = eol + 2; status == 0 && line < end - 2; line = eol + 2) {
        int64_t colon = 0, v0 = 0, v1 = 0;
        eol = tt_http_eol(b, line);
        if (!tt_http_field(b, line, eol, &colon, &v0, &v1)) status = 400;
        else if (c->req.header_count >= TT_HTTP_HEADERS_MAX) status = 431;
        else tt_http_add_header(c, b + line, colon - line, b + v0, v1 - v0);
        if (status == 0) status = tt_http_semantic(c, b + line, colon - line, b + v0, v1 - v0);
    }
    if (status == 0 && c->has_cl && c->has_te) status = 400;
    if (status == 0 && c->has_te && c->http10) status = 400;
    if (status == 0 && c->hosts == 0 && !c->http10) status = 400;
    if (status == 0 && c->remaining > tt_http_max_body) status = 413;
    return status;
}

static bool tt_http_no_eol(const char *p) {
    uint64_t w = tt_swar_load(p);
    return (tt_swar_has(w, '\r') | tt_swar_has(w, '\n')) == 0;
}

static int64_t tt_http_scan(tt_hconn *c) {
    const char *b = c->in;
    while (c->in_len - c->in_pos >= 2 && b[c->in_pos] == '\r' && b[c->in_pos + 1] == '\n') c->in_pos += 2;
    int64_t start = c->in_pos;
    if (c->scan < start) c->scan = start;
    for (int64_t i = c->scan; i < c->in_len; i++) {
        while (i + 8 <= c->in_len && i + 8 - start <= TT_HTTP_HEAD_MAX && tt_http_no_eol(b + i)) {
            i += 8;
            c->scan = i;
        }
        if (i >= c->in_len) break;
        if (i + 1 - start > TT_HTTP_HEAD_MAX) return -431;
        if (b[i] == '\r') {
            if (i + 1 >= c->in_len) break;
            if (b[i + 1] != '\n') return -400;
        } else if (b[i] == '\n') {
            if (i == start || b[i - 1] != '\r') return -400;
            if (i - start >= 3 && b[i - 2] == '\n') return i + 1;
        }
        c->scan = i + 1;
    }
    return 0;
}

static void tt_http_cut(tt_hconn *c) {
    c->req.cut = c->close_req = true;
    tt_http_body_drop(c);
    c->hp = TT_HP_READY;
}

static int tt_http_begin_body(tt_hconn *c) {
    static const char text[] = "HTTP/1.1 100 Continue\r\n\r\n";
    c->hp = c->has_te ? TT_HP_SIZE : c->remaining > 0 ? TT_HP_LENGTH : TT_HP_READY;
    if (c->hp == TT_HP_READY) return 0;
    int64_t most = tt_http_body_cap ? tt_http_body_cap(c) : c->cap, here = c->in_len - c->in_pos;
    if (most < c->cap) c->cap = most;
    if (c->remaining > c->cap && c->remaining > here) {
        tt_http_cut(c);
        return 0;
    }
    if (!tt_http_room(c->remaining)) return 503;
    if (c->expect && !c->http10) {
        ssize_t sent = write(c->fd, text, sizeof text - 1);
        (void)sent;
    }
    return 0;
}

static int tt_http_line(tt_hconn *c, int64_t *eol) {
    int64_t at = c->in_pos;
    while (at < c->in_len && c->in[at] != '\n') at++;
    *eol = at;
    if (at < c->in_len) return 1;
    return c->in_len - c->in_pos > TT_HTTP_LINE_MAX ? -400 : 0;
}

static int tt_http_chunk_size(tt_hconn *c) {
    const char *b = c->in;
    int64_t i = c->in_pos, eol = 0, size = 0, k = i;
    int status = tt_http_line(c, &eol);
    if (status <= 0) return status;
    if (eol == i || b[eol - 1] != '\r' || eol - i > TT_HTTP_LINE_MAX) return -400;
    while (k < eol - 1 && tt_hex_digit((unsigned char)b[k]) >= 0 && k - i < 15) size = size * 16 + tt_hex_digit((unsigned char)b[k++]);
    if (k == i || (k < eol - 1 && b[k] != ';') || !tt_http_text(b + k, eol - 1 - k)) return -400;
    if (size > tt_http_max_body - (int64_t)c->body.len) return -413;
    if (size > c->cap - (int64_t)c->body.len) {
        tt_http_cut(c);
        return 1;
    }
    c->in_pos = eol + 1;
    c->remaining = size;
    c->hp = size == 0 ? TT_HP_TRAILER : TT_HP_DATA;
    return 1;
}

static int tt_http_trailer(tt_hconn *c) {
    const char *b = c->in;
    int64_t i = c->in_pos, eol = 0, colon = 0, v0 = 0, v1 = 0;
    int status = tt_http_line(c, &eol);
    if (status <= 0) return status;
    if (eol == i || b[eol - 1] != '\r') return -400;
    c->trailer += eol + 1 - i;
    if (c->trailer > TT_HTTP_TRAILER_MAX) return -431;
    if (eol - i > 1 && !tt_http_field(b, i, eol - 1, &colon, &v0, &v1)) return -400;
    if (eol - i == 1) c->hp = TT_HP_READY;
    c->in_pos = eol + 1;
    return 1;
}

static int tt_http_body(tt_hconn *c) {
    for (;;) {
        int64_t avail = c->in_len - c->in_pos;
        int step = 1;
        switch (c->hp) {
        case TT_HP_LENGTH:
        case TT_HP_DATA: {
            int64_t take = avail < c->remaining ? avail : c->remaining;
            if (avail == 0) return 0;
            if (!tt_http_room(take)) return -503;
            tt_http_hold(c, c->held + take);
            tt_text_put(&c->body, c->in + c->in_pos, (size_t)take);
            c->in_pos += take;
            c->remaining -= take;
            if (c->remaining == 0) c->hp = c->hp == TT_HP_LENGTH ? TT_HP_READY : TT_HP_CRLF;
            break;
        }
        case TT_HP_CRLF:
            if (avail < 2) return 0;
            if (c->in[c->in_pos] != '\r' || c->in[c->in_pos + 1] != '\n') return -400;
            c->in_pos += 2;
            c->hp = TT_HP_SIZE;
            break;
        case TT_HP_SIZE:
            step = tt_http_chunk_size(c);
            break;
        case TT_HP_TRAILER:
            step = tt_http_trailer(c);
            break;
        default:
            return 1;
        }
        if (step <= 0) return step;
    }
}

static int tt_http_parse(tt_hconn *c) {
    if (c->hp == TT_HP_HEAD) {
        int64_t end = tt_http_scan(c);
        if (end <= 0) return (int)end;
        int status = tt_http_head(c, c->in_pos, end);
        if (status != 0) return -status;
        c->in_pos = c->scan = end;
        status = tt_http_begin_body(c);
        if (status != 0) return -status;
    }
    return tt_http_body(c);
}
