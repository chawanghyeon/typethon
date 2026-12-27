import os
import re
import signal
import socket
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from support.native import SANITIZED, harness_c, link_c

from typethon.codegen.headers import ASYNC, OWN_LOOP, CProgram, header
from typethon.libraries.fastapi.library import HTTP
from typethon.libraries.filesystem.library import SOCKETS
from typethon.middle.library import Header

APP = r"""
typedef struct {
    tt_task task;
    tt_sleep nap;
    tt_response *response;
} nap_job;

static bool is(tt_str *p, const char *text) {
    return p->len == (int64_t)strlen(text) && memcmp(p->ptr, text, (size_t)p->len) == 0;
}

static bool starts(tt_str *p, const char *text) {
    int64_t n = (int64_t)strlen(text);
    return p->len >= n && memcmp(p->ptr, text, (size_t)n) == 0;
}

static void add(tt_response *w, const char *name, const char *value, int64_t n) {
    tt_response_header(w, name, tt_str_new(value, n));
}

static void reply(tt_response *w, int status, const char *body, int64_t n) {
    char length[24];
    snprintf(length, sizeof length, "%lld", (long long)n);
    w->status = status;
    tt_drop_str(&w->body);
    w->body = tt_str_new(body, n);
    add(w, "content-type", "text/plain; charset=utf-8", 25);
    add(w, "content-length", length, (int64_t)strlen(length));
}

static void put(tt_text *t, tt_str *s) { tt_text_put(t, s->ptr, (size_t)s->len); }

static void lit(tt_text *t, const char *s) { tt_text_put(t, s, strlen(s)); }

static void finish(tt_response *w, tt_text *t) {
    reply(w, 200, t->ptr ? t->ptr : "", (int64_t)t->len);
    tt_free(t->ptr);
}

static void pairs_reply(tt_response *w, tt_pairs *ps) {
    tt_text t = {0};
    for (int64_t i = 0; i < ps->len; i++) {
        put(&t, &ps->items[i].name);
        lit(&t, "=");
        put(&t, &ps->items[i].value);
        lit(&t, "\n");
    }
    finish(w, &t);
    tt_pairs_drop(ps);
}

static void route_reply(tt_request *r, tt_response *w, bool redirect) {
    tt_str pattern = tt_no_str();
    tt_request_header(r, "x-pattern", &pattern);
    char *text = tt_alloc((size_t)pattern.len + 1);
    memcpy(text, pattern.ptr, (size_t)pattern.len);
    text[pattern.len] = 0;
    tt_route route;
    tt_text out = {0}, to = {0};
    tt_span spans[8];
    const char *path = r->path.ptr + 2;
    int64_t n = r->path.len - 2;
    if (!tt_route_compile(text, &route)) {
        lit(&out, "invalid");
    } else if (redirect) {
        if (tt_url_redirect_slashes(&route, 1, path, n, &to)) tt_text_put(&out, to.ptr, to.len);
        else lit(&out, "none");
        tt_free(to.ptr);
        tt_route_drop(&route);
    } else {
        bool hit = tt_route_match(&route, path, n, spans);
        lit(&out, hit ? "match:" : "none");
        for (int64_t i = 0; hit && i < route.count; i++) {
            const tt_seg *s = &route.segs[i];
            if (!s->param) continue;
            tt_text_put(&out, s->name, (size_t)s->name_len);
            lit(&out, "=");
            tt_text_put(&out, path + spans[s->index].at, (size_t)spans[s->index].len);
            lit(&out, "|");
        }
        tt_route_drop(&route);
    }
    tt_free(text);
    finish(w, &out);
}

static bool nap_poll(void *frame, tt_task *self) {
    nap_job *job = frame;
    if (!tt_sleep_poll(&job->nap, self)) return false;
    reply(job->response, 200, "slow", 4);
    return true;
}

static void nap_drop(void *frame) { tt_free(frame); }

static bool hang_poll(void *frame, tt_task *self) {
    (void)frame;
    if (!tt_cancel_taken(self)) return false;
    tt_raise(TT_CANCELLED_ERROR, "", 0);
    return true;
}

static tt_task *hang(void) {
    tt_task *task = tt_alloc(sizeof(tt_task));
    *task = (tt_task){.poll = hang_poll, .drop = nap_drop, .frame = task, .state = TT_TASK_READY};
    return task;
}

static tt_task *nap(tt_response *w) {
    nap_job *job = tt_alloc(sizeof(nap_job));
    *job = (nap_job){.response = w};
    job->task = (tt_task){.poll = nap_poll, .drop = nap_drop, .frame = job, .state = TT_TASK_READY};
    job->nap = (tt_sleep){.due = tt_loop_now() + 300000000LL, .armed = false};
    return &job->task;
}

static void info_reply(tt_request *r, tt_response *w) {
    tt_text t = {0};
    put(&t, &r->method);
    lit(&t, "|");
    put(&t, &r->version);
    lit(&t, "|");
    put(&t, &r->raw_path);
    lit(&t, "|");
    put(&t, &r->query);
    lit(&t, "|");
    char numbers[96];
    snprintf(numbers, sizeof numbers, "%lld|%lld", (long long)r->body.len, (long long)r->header_count);
    lit(&t, numbers);
    lit(&t, "|");
    put(&t, &r->client_host);
    finish(w, &t);
}

static void headers_reply(tt_request *r, tt_response *w) {
    tt_text t = {0};
    for (int64_t i = 0; i < r->header_count; i++) {
        put(&t, &r->headers[i].name);
        lit(&t, ": ");
        put(&t, &r->headers[i].value);
        lit(&t, "\n");
    }
    finish(w, &t);
}

static void parsed_reply(tt_request *r, tt_response *w, bool cookies) {
    tt_pairs ps = {0};
    tt_str v;
    if (!cookies) tt_query_parse(r->query.ptr, r->query.len, &ps);
    else if (tt_request_header(r, "cookie", &v)) {
        tt_cookies_add(v.ptr, v.len, &ps);
        tt_pairs_last(&ps);
    }
    pairs_reply(w, &ps);
}

typedef struct {
    tt_task task;
    tt_response *response;
    int64_t left;
} flood_job;

static bool flood_poll(void *frame, tt_task *self) {
    static char block[32768];
    flood_job *job = frame;
    tt_hconn *c = (tt_hconn *)((char *)job->response - offsetof(tt_hconn, resp));
    (void)self;
    if (c->st.state == TT_ST_NONE && !tt_stream_head(c)) return true;
    while (job->left > 0 && tt_stream_unsent(c) <= TT_STREAM_HOLD) {
        memset(block, 'x', sizeof block);
        tt_stream_put(c, block, sizeof block);
        job->left--;
    }
    if (job->left > 0) return false;
    tt_stream_end(c);
    return true;
}

static tt_task *flood(tt_response *w) {
    flood_job *job = tt_alloc(sizeof(flood_job));
    *job = (flood_job){.response = w, .left = 128};
    job->task = (tt_task){.poll = flood_poll, .drop = nap_drop, .frame = job, .state = TT_TASK_READY};
    w->status = 200;
    return &job->task;
}

static void number_reply(tt_response *w, long long number) {
    char text[24];
    int n = snprintf(text, sizeof text, "%lld", number);
    reply(w, 200, text, n);
}

static void load_reply(tt_response *w, const char *path) {
    static long long count;
    size_t cap = 0;
    if (strcmp(path, "/count") == 0) {
        number_reply(w, ++count);
        return;
    }
    if (strcmp(path, "/block") == 0) {
        struct timespec pause = {0, 300000000L};
        nanosleep(&pause, NULL);
    }
    for (tt_hconn *c = tt_srv.active; c; c = c->next) cap = c->out.cap > cap ? c->out.cap : cap;
    number_reply(w, (long long)cap);
}

static void odd_reply(tt_response *w, const char *path) {
    if (strcmp(path, "/inject") == 0) {
        reply(w, 200, "x", 1);
        add(w, "x-test", "a\r\nx-evil: 1", 12);
    } else if (strcmp(path, "/mismatch") == 0) {
        reply(w, 200, "abc", 3);
        tt_drop_str(&w->headers[1].value);
        w->headers[1].value = tt_str_new("10", 2);
    } else if (strcmp(path, "/conflict") == 0) {
        reply(w, 200, "abc", 3);
        add(w, "content-length", "5", 1);
    } else if (strcmp(path, "/repeat") == 0) {
        reply(w, 200, "abc", 3);
        add(w, "content-length", "3", 1);
        add(w, "connection", "keep-alive, close", 17);
    } else if (strcmp(path, "/chunked") == 0) {
        w->status = 200;
        w->body = tt_str_new("chunked-body", 12);
        add(w, "transfer-encoding", "chunked", 7);
    } else if (strcmp(path, "/nolen") == 0) {
        w->status = 200;
        w->body = tt_str_new("nolen", 5);
    } else {
        reply(w, 404, "not found", 9);
    }
}

static tt_task *app(tt_request *r, tt_response *w) {
    tt_str *p = &r->path;
    char path[64] = {0};
    memcpy(path, p->ptr, (size_t)(p->len < 63 ? p->len : 63));
    if (is(p, "/")) reply(w, 200, "hello", 5);
    else if (is(p, "/slow")) return nap(w);
    else if (is(p, "/hang")) return hang();
    else if (is(p, "/flood")) return flood(w);
    else if (is(p, "/count") || is(p, "/block") || is(p, "/cap")) load_reply(w, path);
    else if (starts(p, "/echo")) reply(w, 200, r->body.ptr, r->body.len);
    else if (starts(p, "/path")) reply(w, 200, p->ptr, p->len);
    else if (is(p, "/q")) parsed_reply(r, w, false);
    else if (is(p, "/c")) parsed_reply(r, w, true);
    else if (starts(p, "/m/")) route_reply(r, w, false);
    else if (starts(p, "/r/")) route_reply(r, w, true);
    else if (is(p, "/info")) info_reply(r, w);
    else if (is(p, "/headers")) headers_reply(r, w);
    else if (is(p, "/big")) {
        char *big = tt_alloc(3 << 20);
        memset(big, 'x', 3 << 20);
        reply(w, 200, big, 3 << 20);
        tt_free(big);
    } else odd_reply(w, path);
    return NULL;
}

static void setting(const char *given) {
    const char *eq = strchr(given, '=');
    int64_t value = eq ? atoll(eq + 1) : 0;
    if (strcmp(given, "log") == 0) tt_http_access_log = true;
    if (strncmp(given, "conns=", 6) == 0) tt_http_max_conns = value;
    if (strncmp(given, "graceful=", 9) == 0) tt_http_graceful = value;
    if (strncmp(given, "held=", 5) == 0) tt_http_max_held = value;
    if (strncmp(given, "stall=", 6) == 0) tt_http_stall = value * 1000000;
}

int main(int argc, char **argv) {
    char top;
    tt_runtime_init(&top);
    if (strcmp(argv[1], "limit") == 0) {
        printf("%lld\n", (long long)tt_http_cgroup_limit(argv[2]));
        return 0;
    }
    tt_http_access_log = false;
    for (int i = 2; i < argc; i++) setting(argv[i]);
    int status = tt_http_serve("127.0.0.1", atoi(argv[1]), app);
    tt_out_flush();
    tt_check_allocs();
    return status;
}
"""

GET = b"GET / HTTP/1.1\r\nHost: a\r\n\r\n"


@dataclass
class Reply:
    status: int
    headers: list[tuple[str, str]]
    body: bytes

    def header(self, name: str) -> str | None:
        return next((value for key, value in self.headers if key.lower() == name), None)


class Wire:
    def __init__(self, sock: socket.socket) -> None:
        self.sock = sock
        self.buf = b""

    @classmethod
    def open(cls, port: int) -> Self:
        sock = socket.create_connection(("127.0.0.1", port), timeout=10)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        return cls(sock)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.sock.close()

    def fill(self) -> bool:
        data = self.sock.recv(65536)
        self.buf += data
        return bool(data)

    def until(self, mark: bytes) -> bytes:
        while mark not in self.buf:
            assert self.fill(), f"the server closed the connection; got {self.buf!r}"
        return self.take(self.buf.index(mark) + len(mark))

    def take(self, n: int) -> bytes:
        while len(self.buf) < n:
            assert self.fill()
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def chunks(self) -> bytes:
        body = b""
        while size := int(self.until(b"\r\n")[:-2], 16):
            body += self.take(size)
            assert self.take(2) == b"\r\n"
        assert self.take(2) == b"\r\n"
        return body

    def reply(self, head: bool = False) -> Reply:
        lines = self.until(b"\r\n\r\n").decode("latin-1").split("\r\n")[:-2]
        status = int(lines[0].split()[1])
        headers = [(key, value) for key, _, value in (line.partition(": ") for line in lines[1:])]
        found = Reply(status, headers, b"")
        if head or status in (100, 204, 304):
            return found
        if found.header("transfer-encoding") == "chunked":
            found.body = self.chunks()
        else:
            found.body = self.take(int(found.header("content-length") or 0))
        return found

    def ask(self, raw: bytes, head: bool = False) -> Reply:
        self.sock.sendall(raw)
        return self.reply(head)

    def closed(self) -> bool:
        return not self.buf and self.sock.recv(1) == b""


@dataclass
class Running:
    proc: subprocess.Popen[str]
    port: int
    seen: list[str]

    @classmethod
    def start(cls, binary: Path, *args: str, stdout: int = subprocess.PIPE, trusted: str | None = None) -> Self:
        env = os.environ if trusted is None else {**os.environ, "FORWARDED_ALLOW_IPS": trusted}
        command = [str(binary), "0", *args]
        proc = subprocess.Popen(command, stdout=stdout, stderr=subprocess.PIPE, text=True, env=env)
        assert proc.stderr is not None
        seen: list[str] = []
        while line := proc.stderr.readline():
            seen.append(line)
            found = re.search(r"http://127\.0\.0\.1:(\d+)", line)
            if found:
                return cls(proc, int(found.group(1)), seen)
        raise AssertionError("the server did not start")

    def finish(self) -> str:
        assert self.proc.stderr is not None
        status = self.proc.wait(timeout=30)
        err = "".join(self.seen) + self.proc.stderr.read()
        assert status == 0, err
        assert "still allocated" not in err and "Sanitizer" not in err, err
        return err

    def stop(self) -> str:
        self.proc.send_signal(signal.SIGTERM)
        return self.finish()


def harness_source() -> CProgram:
    return harness_c([*map(header, (*ASYNC, OWN_LOOP, SOCKETS)), *map(Header, HTTP), APP])


def build_harness(work: Path) -> Path:
    return link_c(harness_source(), SANITIZED, work / "server")


def ask(port: int, raw: bytes, head: bool = False) -> Reply:
    with Wire.open(port) as wire:
        return wire.ask(raw, head)
