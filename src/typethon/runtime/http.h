#include <arpa/inet.h>
#include <fcntl.h>
#include <netdb.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sys/socket.h>
#include <time.h>

typedef struct tt_ws tt_ws;

typedef struct {
    tt_str name, value;
} tt_header;

typedef struct {
    tt_str method, path, raw_path, query, version, client_host;
    int client_port;
    tt_header *headers;
    int64_t header_count;
    tt_str body;
    tt_ws *ws;
} tt_request;

typedef struct {
    int status;
    tt_header *headers;
    int64_t header_count;
    tt_str body;
} tt_response;

typedef tt_task *(*tt_app)(tt_request *request, tt_response *response);

enum {
    TT_HTTP_HEAD_MAX = 65536,
    TT_HTTP_HEADERS_MAX = 100,
    TT_HTTP_LINE_MAX = 1024,
    TT_HTTP_TRAILER_MAX = 8192,
    TT_HTTP_BACKLOG = 2048,
    TT_HTTP_CONNS_MAX = 10000,
    TT_HTTP_READ = 16384
};

#define TT_HTTP_IDLE_NS 5000000000LL
#define TT_HTTP_STALL_NS 30000000000LL
#define TT_HTTP_LINGER_NS 2000000000LL

typedef enum { TT_HP_HEAD, TT_HP_LENGTH, TT_HP_SIZE, TT_HP_DATA, TT_HP_CRLF, TT_HP_TRAILER, TT_HP_READY } tt_hp;
enum { TT_PH_READ, TT_PH_APP, TT_PH_WRITE, TT_PH_LINGER, TT_PH_SOCKET };
enum { TT_CONN_STEP, TT_CONN_WAIT, TT_CONN_END };
enum { TT_SP_START, TT_SP_RUN, TT_SP_DRAIN, TT_SP_STOP, TT_SP_END };

typedef struct tt_hconn {
    tt_task task;
    struct tt_hconn *prev, *next;
    int fd, phase, client_port;
    tt_hp hp;
    bool keep, started, http10, close_req, expect, has_cl, has_te, head_only, app_live;
    char *in;
    int64_t in_len, in_pos, in_cap, scan, remaining, trailer, lingered;
    tt_text body, out;
    int64_t out_pos, req_cap, deadline;
    tt_request req;
    tt_response resp;
    tt_task *app;
    tt_str peer;
    tt_sleep timer;
    bool timer_on;
    tt_ws *ws;
} tt_hconn;

typedef struct {
    bool (*upgrade)(tt_hconn *c);
    int (*poll)(tt_hconn *c, tt_task *self);
    void (*release)(tt_hconn *c);
    void (*end)(void);
} tt_http_upgrades;

static const tt_http_upgrades *tt_http_sockets;

static struct {
    tt_app app;
    tt_task task, *hook;
    tt_hconn *active, *pool;
    const char *host;
    int port, listen_fd, phase, status;
    int64_t live, date_sec;
    bool hook_live, drain_logged, shutdown_logged;
    tt_sleep nap;
    char date[64];
} tt_srv;

static bool tt_http_access_log = true;
static bool tt_http_log_on = true;
static int64_t tt_http_max_body = (int64_t)1 << 28;
static int tt_http_bound_port;
static tt_task *(*tt_http_lifespan)(void);
static bool tt_http_ready;

#define tt_http_info(...)                                      \
    do {                                                       \
        if (tt_http_log_on) tt_http_log("INFO", __VA_ARGS__); \
    } while (0)

static void tt_http_put(tt_text *t, const char *s) { tt_text_put(t, s, strlen(s)); }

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
    bool color = isatty(fd);
    if (color) tt_http_putf(t, "\x1b[%dm", level[0] == 'E' ? 31 : level[0] == 'W' ? 33 : 32);
    tt_http_put(t, level);
    if (color) tt_http_put(t, "\x1b[0m");
    tt_http_put(t, ":");
    tt_text_put(t, pad, (size_t)(9 - (int)strlen(level)));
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
    tt_write_error(line.ptr, line.len);
    tt_free(line.ptr);
}

static void tt_http_report(const tt_str *text) {
    tt_http_log("ERROR", "Exception in ASGI application: %.*s", (int)text->len, text->ptr);
}

static void tt_http_report_raised(void) {
    if (!tt_unwinding) return;
    tt_exception e = tt_take();
    tt_http_report(&e.text);
    tt_drop_exception(&e);
    tt_unwinding = false;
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
    struct tm t;
    gmtime_r(&at, &t);
    return snprintf(out, size, "%.3s, %02d %.3s %04d %02d:%02d:%02d GMT", days + t.tm_wday * 3, t.tm_mday,
                    months + t.tm_mon * 3, t.tm_year + 1900, t.tm_hour, t.tm_min, t.tm_sec);
}

static const char *tt_http_date(void) {
    time_t now = time(NULL);
    if ((int64_t)now == tt_srv.date_sec) return tt_srv.date;
    tt_http_time(tt_srv.date, sizeof tt_srv.date, now);
    tt_srv.date_sec = (int64_t)now;
    return tt_srv.date;
}

static void tt_http_status_line(tt_text *t, int status) {
    tt_http_putf(t, "HTTP/1.1 %d %s\r\n", status, tt_http_phrase(status));
    tt_http_put(t, "date: ");
    tt_http_put(t, tt_http_date());
    tt_http_put(t, "\r\nserver: uvicorn\r\n");
}

static int64_t tt_http_eol(const char *b, int64_t i) {
    while (b[i] != '\r') i++;
    return i;
}

static void tt_http_nonblock(int fd) {
    fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK);
    fcntl(fd, F_SETFD, FD_CLOEXEC);
}

static void tt_http_close_fd(int fd) {
#ifdef TT_HAS_FD_FORGET
    tt_fd_forget(fd);
#endif
    close(fd);
}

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

static void tt_response_header(tt_response *r, const char *name, tt_str value) {
    int64_t cap = 8;
    while (cap < r->header_count) cap *= 2;
    if (r->headers == NULL || r->header_count == cap) {
        int64_t grown = r->headers == NULL ? 8 : cap * 2;
        r->headers = tt_realloc(r->headers, (size_t)tt_size(0, grown, (int64_t)sizeof(tt_header)));
    }
    r->headers[r->header_count++] = (tt_header){tt_str_new(name, (int64_t)strlen(name)), value};
}

static void tt_http_headers_drop(tt_header *headers, int64_t count) {
    for (int64_t i = 0; i < count; i++) {
        tt_drop_str(&headers[i].name);
        tt_drop_str(&headers[i].value);
    }
    tt_free(headers);
}

static void tt_http_req_drop(tt_hconn *c) {
    tt_request *r = &c->req;
    tt_drop_str(&r->method);
    tt_drop_str(&r->path);
    tt_drop_str(&r->raw_path);
    tt_drop_str(&r->query);
    tt_drop_str(&r->version);
    tt_drop_str(&r->body);
    tt_http_headers_drop(r->headers, r->header_count);
    *r = (tt_request){0};
    c->req_cap = 0;
}

static void tt_http_resp_drop(tt_hconn *c) {
    tt_response *resp = &c->resp;
    tt_http_headers_drop(resp->headers, resp->header_count);
    tt_drop_str(&resp->body);
    *resp = (tt_response){0};
}

static void tt_http_req_start(tt_hconn *c) {
    c->hp = TT_HP_HEAD;
    c->http10 = c->close_req = c->expect = c->has_cl = c->has_te = c->head_only = false;
    c->remaining = c->trailer = 0;
}

static void tt_http_add_header(tt_hconn *c, const char *name, int64_t nn, const char *v, int64_t vn) {
    tt_request *r = &c->req;
    if (r->header_count == c->req_cap) {
        c->req_cap = c->req_cap ? c->req_cap * 2 : 16;
        r->headers = tt_realloc(r->headers, (size_t)tt_size(0, c->req_cap, (int64_t)sizeof(tt_header)));
    }
    tt_str key = tt_str_alloc(nn, nn);
    for (int64_t i = 0; i < nn; i++) key.ptr[i] = (char)tolower((unsigned char)name[i]);
    r->headers[r->header_count++] = (tt_header){key, tt_str_new(v, vn)};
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
    }
    return 0;
}

static int tt_http_target(tt_hconn *c, const char *b, int64_t t0, int64_t t1) {
    int64_t p0 = t0, end = t1, q;
    for (int64_t i = t0; i < t1; i++) {
        if ((unsigned char)b[i] <= 0x20 || (unsigned char)b[i] >= 0x7F) return 400;
        if (b[i] == '#' && end == t1) end = i;
    }
    if (b[p0] != '/') {
        int64_t skip = end - t0 > 7 && tt_http_ieq(b + t0, 7, "http://") ? 7 : 0;
        if (end - t0 > 8 && tt_http_ieq(b + t0, 8, "https://")) skip = 8;
        if (skip == 0) return 400;
        for (p0 = t0 + skip; p0 < end && b[p0] != '/' && b[p0] != '?'; p0++) {
        }
        if (p0 >= end || b[p0] != '/') return 400;
    }
    for (q = p0; q < end && b[q] != '?'; q++) {
    }
    c->req.raw_path = tt_str_new(b + p0, q - p0);
    c->req.path = tt_url_decode(b + p0, q - p0, false);
    c->req.query = q < end ? tt_str_new(b + q + 1, end - q - 1) : tt_no_str();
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
    c->req.method = tt_str_new(b + s, m - s);
    c->req.version = tt_str_new(c->http10 ? "1.0" : "1.1", 3);
    c->head_only = tt_http_ieq(b + s, m - s, "head");
    return tt_http_target(c, b, t0, t1);
}

static int tt_http_head(tt_hconn *c, int64_t start, int64_t end) {
    const char *b = c->in;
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
    if (status == 0 && c->remaining > tt_http_max_body) status = 413;
    return status;
}

static int64_t tt_http_scan(tt_hconn *c) {
    const char *b = c->in;
    while (c->in_len - c->in_pos >= 2 && b[c->in_pos] == '\r' && b[c->in_pos + 1] == '\n') c->in_pos += 2;
    int64_t start = c->in_pos;
    if (c->scan < start) c->scan = start;
    for (int64_t i = c->scan; i < c->in_len; i++) {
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

static void tt_http_begin_body(tt_hconn *c) {
    static const char text[] = "HTTP/1.1 100 Continue\r\n\r\n";
    c->hp = c->has_te ? TT_HP_SIZE : c->remaining > 0 ? TT_HP_LENGTH : TT_HP_READY;
    if (c->expect && c->hp != TT_HP_READY && !c->http10) {
        ssize_t sent = write(c->fd, text, sizeof text - 1);
        (void)sent;
    }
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
        tt_http_begin_body(c);
    }
    return tt_http_body(c);
}

static int64_t tt_http_fill(tt_hconn *c) {
    if (c->in_pos > 0) {
        int64_t rest = c->in_len - c->in_pos;
        if (rest > 0) memmove(c->in, c->in + c->in_pos, (size_t)rest);
        c->scan = c->scan > c->in_pos ? c->scan - c->in_pos : 0;
        c->in_len = rest;
        c->in_pos = 0;
    }
    if (c->in_cap - c->in_len < TT_HTTP_READ) {
        c->in_cap = tt_grown(c->in_cap, c->in_len + TT_HTTP_READ, 4096);
        c->in = tt_realloc(c->in, (size_t)c->in_cap);
    }
    for (;;) {
        ssize_t n = read(c->fd, c->in + c->in_len, (size_t)(c->in_cap - c->in_len));
        if (n > 0) {
            c->in_len += n;
            return n;
        }
        if (n == 0) return 0;
        if (errno == EINTR) continue;
        return errno == EAGAIN || errno == EWOULDBLOCK ? -1 : -2;
    }
}

static int tt_conn_block(tt_hconn *c, tt_task *self, bool for_write) {
    int64_t now = tt_loop_now();
    if (now >= c->deadline) return -1;
    if (tt_fd_ready(c->fd, for_write, self)) return 0;
    if (!c->timer_on || c->timer.due > c->deadline || now >= c->timer.due) {
        c->timer = (tt_sleep){.due = c->deadline, .armed = false};
        c->timer_on = true;
        tt_sleep_poll(&c->timer, self);
    }
    return 1;
}

static void tt_conn_stall(tt_hconn *c) { c->deadline = tt_loop_now() + TT_HTTP_STALL_NS; }

static int tt_conn_wait(tt_hconn *c, tt_task *self, bool for_write) {
    int blocked = tt_conn_block(c, self, for_write);
    return blocked == 0 ? TT_CONN_STEP : blocked < 0 ? TT_CONN_END : TT_CONN_WAIT;
}

static void tt_http_lower(tt_text *t, const char *p, int64_t n) {
    for (int64_t i = 0; i < n; i++) {
        char c = (char)tolower((unsigned char)p[i]);
        tt_text_put(t, &c, 1);
    }
}

static void tt_http_simple(tt_hconn *c, int status, const char *msg, bool chunked) {
    tt_text *out = &c->out;
    size_t n = strlen(msg);
    tt_http_status_line(out, status);
    tt_http_put(out, "content-type: text/plain; charset=utf-8\r\n");
    if (chunked) {
        tt_http_put(out, "connection: close\r\ntransfer-encoding: chunked\r\n\r\n");
        tt_http_putf(out, "%zx\r\n%s\r\n0\r\n\r\n", n, msg);
    } else {
        tt_http_putf(out, "content-length: %zu\r\nconnection: close\r\n\r\n%s", n, msg);
    }
    c->keep = false;
}

static void tt_http_access(tt_hconn *c, int status) {
    static const char versions[] = " HTTP/";
    tt_request *r = &c->req;
    tt_text line = {0};
    bool color = isatty(1);
    if (!tt_http_access_log) return;
    tt_http_prefix(&line, "INFO", 1);
    tt_http_putf(&line, "%.*s:%d - \"", (int)c->peer.len, c->peer.ptr, c->client_port);
    tt_text_put(&line, r->method.ptr, (size_t)r->method.len);
    tt_text_put(&line, " ", 1);
    tt_url_quote(r->path.ptr, r->path.len, "/", &line);
    if (r->query.len > 0) {
        tt_text_put(&line, "?", 1);
        tt_text_put(&line, r->query.ptr, (size_t)r->query.len);
    }
    tt_text_put(&line, versions, sizeof versions - 1);
    tt_text_put(&line, r->version.ptr, (size_t)r->version.len);
    tt_http_put(&line, "\" ");
    int shade = status / 100 == 2 ? 32 : status / 100 == 3 ? 33 : status / 100 == 4 ? 31 : status / 100 == 5 ? 91 : 37;
    if (color) tt_http_putf(&line, "\x1b[%dm", shade);
    tt_http_putf(&line, "%d %s", status, tt_http_phrase(status));
    if (color) tt_http_put(&line, "\x1b[0m");
    tt_http_put(&line, "\n");
    tt_out_put(line.ptr, line.len);
    tt_out_flush();
    tt_free(line.ptr);
}

static bool tt_http_frame(tt_hconn *c) {
    tt_response *r = &c->resp;
    tt_text *out = &c->out;
    bool bodyless = c->head_only || r->status == 204 || r->status == 304, closing = false;
    int64_t length = -1;
    int chunked = -1;
    if (r->status < 200 || r->status > 599) return false;
    tt_http_status_line(out, r->status);
    for (int64_t i = 0; i < r->header_count; i++) {
        tt_str *n = &r->headers[i].name, *v = &r->headers[i].value;
        if (!tt_http_token(n->ptr, n->len) || !tt_http_text(v->ptr, v->len)) return false;
        if (tt_http_ieq(n->ptr, n->len, "content-length") && chunked < 0) {
            length = tt_http_digits(v->ptr, v->len);
            chunked = 0;
        } else if (tt_http_ieq(n->ptr, n->len, "transfer-encoding") && tt_http_ieq(v->ptr, v->len, "chunked")) {
            length = 0;
            chunked = 1;
        } else if (tt_http_ieq(n->ptr, n->len, "connection") && tt_http_ieq(v->ptr, v->len, "close")) {
            closing = true;
        }
        tt_http_lower(out, n->ptr, n->len);
        tt_http_put(out, ": ");
        tt_text_put(out, v->ptr, (size_t)v->len);
        tt_http_put(out, "\r\n");
    }
    if (chunked == 0 && length < 0) return false;
    if (closing || (c->close_req && !c->http10)) {
        c->keep = false;
        if (!closing) tt_http_put(out, "connection: close\r\n");
    }
    if (chunked < 0 && !bodyless) tt_http_put(out, "transfer-encoding: chunked\r\n");
    tt_http_put(out, "\r\n");
    if (bodyless) return true;
    if (chunked != 0 && r->body.len > 0) tt_http_putf(out, "%llx\r\n", (unsigned long long)r->body.len);
    tt_text_put(out, r->body.ptr, (size_t)r->body.len);
    if (chunked != 0) tt_http_put(out, r->body.len > 0 ? "\r\n0\r\n\r\n" : "0\r\n\r\n");
    return chunked != 0 || length == r->body.len;
}

static void tt_http_answer(tt_hconn *c, bool raised) {
    c->out.len = 0;
    if (!raised && tt_http_frame(c)) {
        tt_http_access(c, c->resp.status);
        return;
    }
    if (!raised) tt_http_log("ERROR", "The application sent an invalid response");
    c->out.len = 0;
    tt_http_simple(c, 500, "Internal Server Error", true);
    tt_http_access(c, 500);
}

static int tt_conn_fail(tt_hconn *c, int status) {
    c->out.len = 0;
    tt_http_simple(c, status, status == 400 ? "Invalid HTTP request received." : tt_http_phrase(status), false);
    c->phase = TT_PH_WRITE;
    c->out_pos = 0;
    tt_conn_stall(c);
    return TT_CONN_STEP;
}

static int tt_conn_dispatch(tt_hconn *c) {
    tt_request *r = &c->req;
    r->body = tt_text_take(&c->body);
    r->client_host = c->peer;
    r->client_port = c->client_port;
    c->keep = !c->close_req && !c->http10 && !tt_loop_stopping();
    if (tt_http_sockets && tt_http_sockets->upgrade(c)) return TT_CONN_STEP;
    c->phase = TT_PH_APP;
    c->app_live = false;
    return TT_CONN_STEP;
}

static int tt_conn_read(tt_hconn *c, tt_task *self) {
    for (;;) {
        int state = tt_http_parse(c);
        if (state < 0) return tt_conn_fail(c, -state);
        if (state > 0) return tt_conn_dispatch(c);
        if (tt_loop_stopping() && !c->started) return TT_CONN_END;
        int64_t n = tt_http_fill(c);
        if (n > 0) {
            c->started = true;
            tt_conn_stall(c);
            continue;
        }
        if (n == 0 || n < -1) return TT_CONN_END;
        int w = tt_conn_wait(c, self, false);
        if (w != TT_CONN_STEP) return w;
    }
}

static void tt_conn_begin(tt_hconn *c) {
    c->resp = (tt_response){.status = 200, .body = tt_no_str()};
    c->app = tt_srv.app(&c->req, &c->resp);
    c->app_live = true;
}

static int tt_conn_app(tt_hconn *c, tt_task *self) {
    if (!c->app_live) tt_conn_begin(c);
    tt_task *t = c->app;
    if (t && !t->poll(t->frame, self)) return TT_CONN_WAIT;
    bool raised = tt_unwinding;
    tt_http_report_raised();
    if (t && t->drop) t->drop(t->frame);
    c->app = NULL;
    tt_http_answer(c, raised);
    c->phase = TT_PH_WRITE;
    c->out_pos = 0;
    tt_conn_stall(c);
    return TT_CONN_STEP;
}

static int tt_conn_next(tt_hconn *c) {
    tt_http_req_drop(c);
    tt_http_resp_drop(c);
    c->out.len = 0;
    c->out_pos = 0;
    if (!c->keep || tt_loop_stopping()) {
        shutdown(c->fd, SHUT_WR);
        c->phase = TT_PH_LINGER;
        c->deadline = tt_loop_now() + TT_HTTP_LINGER_NS;
        return TT_CONN_STEP;
    }
    if (c->in_pos == c->in_len) {
        c->in_pos = c->in_len = c->scan = 0;
        if (c->in_cap > 65536) {
            tt_free(c->in);
            c->in = NULL;
            c->in_cap = 0;
        }
    }
    tt_http_req_start(c);
    c->phase = TT_PH_READ;
    c->started = c->in_len > c->in_pos;
    c->deadline = tt_loop_now() + (c->started ? TT_HTTP_STALL_NS : TT_HTTP_IDLE_NS);
    return TT_CONN_STEP;
}

static bool tt_http_full(ssize_t n) { return n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK); }

static int tt_conn_push(tt_hconn *c) {
    ssize_t n;
    do n = write(c->fd, c->out.ptr + c->out_pos, c->out.len - (size_t)c->out_pos);
    while (n < 0 && errno == EINTR);
    if (n > 0) c->out_pos += n;
    return n > 0 ? 1 : tt_http_full(n) ? 0 : -1;
}

static int tt_conn_write(tt_hconn *c, tt_task *self) {
    while (c->out_pos < (int64_t)c->out.len) {
        int pushed = tt_conn_push(c);
        if (pushed > 0) {
            tt_conn_stall(c);
            continue;
        }
        if (pushed < 0) return TT_CONN_END;
        int w = tt_conn_wait(c, self, true);
        if (w != TT_CONN_STEP) return w;
    }
    return tt_conn_next(c);
}

static int tt_conn_linger(tt_hconn *c, tt_task *self) {
    char sink[4096];
    for (;;) {
        ssize_t n = read(c->fd, sink, sizeof sink);
        if (n > 0) {
            c->lingered += n;
            if (c->lingered > ((int64_t)1 << 20)) return TT_CONN_END;
            continue;
        }
        if (n == 0 || (errno != EINTR && errno != EAGAIN && errno != EWOULDBLOCK)) return TT_CONN_END;
        if (errno == EINTR) continue;
        if (tt_loop_stopping()) return TT_CONN_END;
        int w = tt_conn_wait(c, self, false);
        if (w != TT_CONN_STEP) return w;
    }
}

static void tt_conn_release(tt_hconn *c) {
    if (c->fd >= 0) tt_http_close_fd(c->fd);
    c->fd = -1;
    tt_http_req_drop(c);
    tt_http_resp_drop(c);
    if (tt_http_sockets) tt_http_sockets->release(c);
    tt_free(c->in);
    tt_free(c->body.ptr);
    tt_free(c->out.ptr);
    tt_drop_str(&c->peer);
    c->in = NULL;
    c->body = c->out = (tt_text){0};
    c->peer = (tt_str){0};
    if (c->prev) c->prev->next = c->next;
    else tt_srv.active = c->next;
    if (c->next) c->next->prev = c->prev;
    c->next = tt_srv.pool;
    tt_srv.pool = c;
    tt_srv.live--;
    if (tt_loop_stopping()) tt_task_wake(&tt_srv.task);
}

static bool tt_conn_poll(void *frame, tt_task *self) {
    tt_hconn *c = frame;
    for (;;) {
        int r = c->phase == TT_PH_READ    ? tt_conn_read(c, self)
                : c->phase == TT_PH_APP   ? tt_conn_app(c, self)
                : c->phase == TT_PH_WRITE ? tt_conn_write(c, self)
                : c->phase == TT_PH_SOCKET ? tt_http_sockets->poll(c, self)
                                          : tt_conn_linger(c, self);
        if (r == TT_CONN_STEP) continue;
        if (r == TT_CONN_WAIT) return false;
        tt_conn_release(c);
        return true;
    }
}

static int tt_http_address(struct sockaddr_storage *ss, char *host, size_t size) {
    host[0] = 0;
    if (ss->ss_family == AF_INET) {
        struct sockaddr_in *a = (struct sockaddr_in *)ss;
        inet_ntop(AF_INET, &a->sin_addr, host, (socklen_t)size);
        return ntohs(a->sin_port);
    }
    if (ss->ss_family == AF_INET6) {
        struct sockaddr_in6 *a = (struct sockaddr_in6 *)ss;
        inet_ntop(AF_INET6, &a->sin6_addr, host, (socklen_t)size);
        return ntohs(a->sin6_port);
    }
    return 0;
}

static void tt_http_adopt(int fd, struct sockaddr_storage *ss) {
    char host[INET6_ADDRSTRLEN + 1];
    int one = 1;
    if (tt_srv.live >= TT_HTTP_CONNS_MAX) {
        close(fd);
        return;
    }
    tt_http_nonblock(fd);
    setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
    tt_hconn *c = tt_srv.pool;
    if (c) tt_srv.pool = c->next;
    else c = tt_alloc(sizeof(tt_hconn));
    memset(c, 0, sizeof *c);
    c->task = (tt_task){.poll = tt_conn_poll, .frame = c, .state = TT_TASK_READY};
    c->fd = fd;
    c->client_port = tt_http_address(ss, host, sizeof host);
    c->peer = tt_str_new(host, (int64_t)strlen(host));
    c->next = tt_srv.active;
    if (c->next) c->next->prev = c;
    tt_srv.active = c;
    tt_srv.live++;
    tt_http_req_start(c);
    c->deadline = tt_loop_now() + TT_HTTP_IDLE_NS;
    tt_task_spawn(&c->task);
}

static int tt_http_accept_all(void) {
    for (int accepted = 0; accepted < 64;) {
        struct sockaddr_storage ss;
        socklen_t len = sizeof ss;
        int fd = accept(tt_srv.listen_fd, (struct sockaddr *)&ss, &len);
        if (fd >= 0) {
            tt_http_adopt(fd, &ss);
            accepted++;
        } else if (errno != EINTR && errno != ECONNABORTED) {
            return errno == EAGAIN || errno == EWOULDBLOCK ? 0 : errno;
        }
    }
    return 0;
}

static bool tt_http_listen(void) {
    struct addrinfo hints = {.ai_family = AF_UNSPEC, .ai_socktype = SOCK_STREAM, .ai_flags = AI_PASSIVE};
    struct addrinfo *found = NULL;
    char service[16], text[128];
    int fail = EADDRNOTAVAIL, on = 1;
    snprintf(service, sizeof service, "%d", tt_srv.port);
    if (getaddrinfo(tt_srv.host, service, &hints, &found) != 0) found = NULL;
    for (struct addrinfo *ai = found; ai != NULL && tt_srv.listen_fd < 0; ai = ai->ai_next) {
        int fd = socket(ai->ai_family, ai->ai_socktype, ai->ai_protocol);
        if (fd < 0) {
            fail = errno;
            continue;
        }
        setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &on, sizeof on);
        if (bind(fd, ai->ai_addr, ai->ai_addrlen) == 0 && listen(fd, TT_HTTP_BACKLOG) == 0) tt_srv.listen_fd = fd;
        else fail = errno;
        if (tt_srv.listen_fd != fd) close(fd);
    }
    if (found) freeaddrinfo(found);
    if (tt_srv.listen_fd < 0) {
        snprintf(text, sizeof text, "%s", strerror(fail));
        for (char *p = text; *p; p++) *p = (char)tolower((unsigned char)*p);
        tt_http_log("ERROR", "[Errno %d] error while attempting to bind on address ('%s', %d): %s", fail, tt_srv.host,
                    tt_srv.port, text);
        return false;
    }
    struct sockaddr_storage ss;
    socklen_t len = sizeof ss;
    tt_http_nonblock(tt_srv.listen_fd);
    getsockname(tt_srv.listen_fd, (struct sockaddr *)&ss, &len);
    tt_http_bound_port = tt_http_address(&ss, text, sizeof text);
    return true;
}

static void tt_http_hook_end(void) {
    tt_task *h = tt_srv.hook;
    if (h->drop) h->drop(h->frame);
    tt_srv.hook = NULL;
    tt_srv.hook_live = false;
}

static bool tt_http_begun(tt_task *self) {
    if (!tt_http_lifespan) return true;
    if (!tt_srv.hook_live) {
        tt_srv.hook = tt_http_lifespan();
        tt_srv.hook_live = true;
    }
    if (tt_srv.hook->poll(tt_srv.hook->frame, self)) {
        tt_http_hook_end();
        return true;
    }
    return tt_http_ready;
}

static bool tt_http_ended(tt_task *self) {
    tt_resumed = true;
    if (!tt_srv.hook_live) return true;
    if (!tt_srv.hook->poll(tt_srv.hook->frame, self)) return false;
    tt_http_hook_end();
    return true;
}

static bool tt_srv_start(tt_task *self) {
    if (!tt_http_begun(self)) return false;
    if (tt_http_lifespan && tt_unwinding) {
        tt_http_report_raised();
        tt_http_log("ERROR", "Application startup failed. Exiting.");
        tt_srv.status = 3;
        tt_srv.phase = TT_SP_END;
        return true;
    }
    tt_http_info("Application startup complete.");
    if (!tt_http_listen()) {
        tt_srv.status = 3;
        tt_srv.phase = TT_SP_STOP;
        return true;
    }
    tt_http_info(strchr(tt_srv.host, ':') ? "Uvicorn running on http://[%s]:%d (Press CTRL+C to quit)"
                                           : "Uvicorn running on http://%s:%d (Press CTRL+C to quit)",
                 tt_srv.host, tt_http_bound_port);
    tt_srv.phase = TT_SP_RUN;
    return true;
}

static void tt_srv_nap(void) { tt_srv.nap = (tt_sleep){.due = tt_loop_now() + 100000000LL, .armed = false}; }

static bool tt_srv_run(tt_task *self) {
    if (tt_stop_wait(self)) {
        tt_http_info("Shutting down");
        tt_http_close_fd(tt_srv.listen_fd);
        tt_srv.listen_fd = -1;
        for (tt_hconn *c = tt_srv.active; c; c = c->next) tt_task_wake(&c->task);
        tt_sleep_cancel(&tt_srv.nap);
        tt_srv_nap();
        tt_srv.phase = TT_SP_DRAIN;
        return true;
    }
    int err = tt_http_accept_all();
    if (err != 0) {
        tt_srv_nap();
        tt_sleep_poll(&tt_srv.nap, self);
        return false;
    }
    return tt_fd_ready(tt_srv.listen_fd, false, self);
}

static bool tt_srv_drain(tt_task *self) {
    if (tt_srv.live > 0) {
        if (tt_srv.drain_logged || !tt_sleep_poll(&tt_srv.nap, self)) return false;
        tt_http_info("Waiting for connections to close. (CTRL+C to force quit)");
        tt_srv.drain_logged = true;
        return false;
    }
    tt_sleep_cancel(&tt_srv.nap);
    tt_srv.phase = TT_SP_STOP;
    return true;
}

static bool tt_srv_stop(tt_task *self) {
    if (!tt_srv.shutdown_logged) tt_http_info("Waiting for application shutdown.");
    tt_srv.shutdown_logged = true;
    if (!tt_http_ended(self)) return false;
    if (!tt_unwinding) tt_http_info("Application shutdown complete.");
    tt_http_report_raised();
    tt_http_info("Finished server process [%d]", (int)getpid());
    tt_srv.phase = TT_SP_END;
    return true;
}

static bool tt_srv_poll(void *frame, tt_task *self) {
    (void)frame;
    for (;;) {
        bool go = true;
        if (tt_srv.phase == TT_SP_START) go = tt_srv_start(self);
        else if (tt_srv.phase == TT_SP_RUN) go = tt_srv_run(self);
        else if (tt_srv.phase == TT_SP_STOP) go = tt_srv_stop(self);
        else if (tt_srv.phase == TT_SP_DRAIN) go = tt_srv_drain(self);
        else return true;
        if (!go) return false;
    }
}

static int tt_http_serve(const char *host, int port, tt_app app) {
    memset(&tt_srv, 0, sizeof tt_srv);
    tt_srv.app = app;
    tt_srv.host = host;
    tt_srv.port = port;
    tt_srv.listen_fd = -1;
    tt_srv.date_sec = -1;
    tt_http_info("Started server process [%d]", (int)getpid());
    tt_http_info("Waiting for application startup.");
    tt_srv.task = (tt_task){.poll = tt_srv_poll, .state = TT_TASK_READY};
    tt_loop_run(&tt_srv.task);
    while (tt_srv.pool) {
        tt_hconn *next = tt_srv.pool->next;
        tt_free(tt_srv.pool);
        tt_srv.pool = next;
    }
    if (tt_http_sockets) tt_http_sockets->end();
    return tt_srv.status;
}
