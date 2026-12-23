import random
import re
import signal
import socket
import struct
import subprocess
import time
from collections.abc import Iterator
from dataclasses import dataclass
from http.cookies import _unquote
from pathlib import Path
from typing import Self
from urllib.parse import parse_qsl, quote, unquote

import pytest
from starlette.routing import compile_path
from support.native import harness_c

from typethon import driver
from typethon.codegen.headers import ASYNC, HTTP, header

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
    else if (tt_request_header(r, "cookie", &v)) tt_cookies_parse(v.ptr, v.len, &ps);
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

int main(int argc, char **argv) {
    char top;
    tt_runtime_init(&top);
    tt_http_access_log = argc > 2;
    int status = tt_http_serve("127.0.0.1", atoi(argv[1]), app);
    tt_out_flush();
    tt_check_allocs();
    return status;
}
"""

FULL = b"POST /echo HTTP/1.1\r\nHost: a\r\nContent-Length: 11\r\n\r\nhello world"
CHUNKED = b"POST /echo HTTP/1.1\r\nHost: a\r\nTransfer-Encoding: chunked\r\n\r\n5\r\nhello\r\n0\r\n\r\n"
GET = b"GET / HTTP/1.1\r\nHost: a\r\n\r\n"
CHUNK_HEAD = b"POST / HTTP/1.1\r\nHost: a\r\nTransfer-Encoding: chunked\r\n\r\n"
LENGTH_HEAD = b"POST / HTTP/1.1\r\nHost: a\r\nContent-Length: 1\r\n"

INVALID = {
    "bare-cr": b"GET / HTTP/1.1\r\nHost: x\rX: y\r\n\r\n",
    "bare-lf": b"GET / HTTP/1.1\nHost: x\n\n",
    "bare-lf-in-header": b"GET / HTTP/1.1\r\nHost: x\nX: y\r\n\r\n",
    "duplicate-length": LENGTH_HEAD + b"Content-Length: 1\r\n\r\na",
    "conflicting-length": LENGTH_HEAD + b"Content-Length: 2\r\n\r\nab",
    "length-list": b"POST / HTTP/1.1\r\nHost: a\r\nContent-Length: 1, 1\r\n\r\na",
    "length-sign": b"POST / HTTP/1.1\r\nHost: a\r\nContent-Length: +1\r\n\r\na",
    "length-and-encoding": LENGTH_HEAD + b"Transfer-Encoding: chunked\r\n\r\n0\r\n\r\n",
    "encoding-and-length": CHUNK_HEAD[:-2] + b"Content-Length: 1\r\n\r\n0\r\n\r\n",
    "encoding-twice": CHUNK_HEAD[:-2] + b"Transfer-Encoding: chunked\r\n\r\n0\r\n\r\n",
    "unknown-encoding": b"POST / HTTP/1.1\r\nHost: a\r\nTransfer-Encoding: gzip, chunked\r\n\r\n0\r\n\r\n",
    "encoding-in-1.0": b"POST / HTTP/1.0\r\nTransfer-Encoding: chunked\r\n\r\n0\r\n\r\n",
    "chunk-not-hex": CHUNK_HEAD + b"zz\r\n",
    "chunk-empty": CHUNK_HEAD + b"\r\n",
    "chunk-negative": CHUNK_HEAD + b"-1\r\n",
    "chunk-too-long": CHUNK_HEAD + b"1" + b"0" * 20 + b"\r\n",
    "chunk-without-crlf": CHUNK_HEAD + b"1\r\nab0\r\n\r\n",
    "chunk-bare-lf": CHUNK_HEAD + b"1\nA\r\n0\r\n\r\n",
    "chunk-extension-control": CHUNK_HEAD + b"1;a\x01\r\nA\r\n0\r\n\r\n",
    "space-before-colon": b"GET / HTTP/1.1\r\nHost : x\r\n\r\n",
    "obs-fold": b"GET / HTTP/1.1\r\nHost: x\r\n y\r\n\r\n",
    "nul-in-value": b"GET / HTTP/1.1\r\nHost: a\r\nX: a\x00b\r\n\r\n",
    "bad-version": b"GET / HTTP/2.0\r\nHost: a\r\n\r\n",
    "no-version": b"GET /\r\n\r\n",
    "lowercase-method": b"get / HTTP/1.1\r\nHost: a\r\n\r\n",
    "unknown-method": b"FOO / HTTP/1.1\r\nHost: a\r\n\r\n",
    "no-slash": b"GET x HTTP/1.1\r\nHost: a\r\n\r\n",
    "double-space": b"GET  / HTTP/1.1\r\nHost: a\r\n\r\n",
    "no-host": b"GET / HTTP/1.1\r\n\r\n",
    "two-hosts": b"GET / HTTP/1.1\r\nHost: a\r\nHost: a\r\n\r\n",
    "non-ascii-target": "GET /é HTTP/1.1\r\nHost: a\r\n\r\n".encode(),
}

PATHS = [
    "/path/a%20b",
    "/path/%FF",
    "/path/%E2%82",
    "/path/%E2%82%AC%F0%9F%98%80",
    "/path/%ED%A0%80",
    "/path/%C0%AF",
    "/path/a+b",
    "/path/%zz%4",
    "/path/%00x",
    "/path/%F0%9F%98",
    "/path/100%",
    "/path/x#y",
    "/path/%e2%82%ac",
]

QUERIES = [
    "a=1&b=2",
    "a=1&&b",
    "x=%E2%82%AC&y=%FF",
    "a+b=c+d",
    "=v&k=",
    "a=b=c",
    "%zz=%4",
    "k=%e2%82",
    "&",
    "a;b=c",
    "",
]

COOKIES = [
    b"a=1; b=2",
    b"  a = 1 ;b=2  ",
    b"=x; y",
    b'a="q\\"r"',
    b'a="\\101\\102\\377"',
    b"a=1; a=2",
    b";;",
    b"k=v=w",
    b'"x"',
    b'a="',
    b"a=\xe9",
    b'a="\\\\n"',
    b"a=b;;c=d;",
    b'q="\\0"',
    b"a=\t1\t",
]

ROUTES = [
    ("/items/{id}", "/items/5"),
    ("/items/{id:int}", "/items/5"),
    ("/items/{id:int}", "/items/x"),
    ("/items/{id:int}", "/items/5%0A"),
    ("/items/{id}", "/items/5%0A"),
    ("/files/{p:path}", "/files/a/b/c"),
    ("/files/{p:path}", "/files/a%0Ab"),
    ("/files/{p:path}/edit", "/files/a/b/edit"),
    ("/f/{x:float}", "/f/1.5"),
    ("/f/{x:float}", "/f/1."),
    ("/f/{x:float}.json", "/f/1.5.json"),
    ("/f/{x:float}.5", "/f/1.5"),
    ("/f/{x:float}5", "/f/12.345"),
    ("/f/{x:float}{y:int}", "/f/1.25"),
    ("/i/{x:int}{y:int}", "/i/123"),
    ("/u/{u:uuid}/{n:int}", "/u/123e4567-e89b-12d3-a456-426614174000/7"),
    ("/s/{a}-{b}-{c}", "/s/1-2-3-4"),
    ("/p/{a:path}/{b:path}", "/p/x/y/z/"),
    ("/u/{u:uuid}", "/u/123e4567-e89b-12d3-a456-426614174000"),
    ("/u/{u:uuid}", "/u/123"),
    ("/{a}/{b}", "/x/y"),
    ("/{a}/{a}", "/x/y"),
    ("/{a:nope}", "/x"),
    ("/a{b", "/a{b"),
    ("/static", "/static"),
    ("/static", "/static/"),
    ("/{a}{b}", "/xy"),
]

SLASHES = [
    ("/items/", "/items"),
    ("/items", "/items/"),
    ("/items/{id}", "/items/5/"),
    ("/", "/"),
    ("/a", "/b"),
    ("/a/", "/a//"),
]

DATE = re.compile(r"[A-Z][a-z]{2}, \d{2} [A-Z][a-z]{2} \d{4} \d{2}:\d{2}:\d{2} GMT")
STATUSES = {200, 400, 404, 413, 431, 500}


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

    def closed(self) -> bool:
        return not self.buf and self.sock.recv(1) == b""


@dataclass
class Running:
    proc: subprocess.Popen[str]
    port: int
    seen: list[str]

    @classmethod
    def start(cls, binary: Path, *args: str) -> Self:
        proc = subprocess.Popen([str(binary), "0", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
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


def harness_source() -> str:
    return harness_c([*(header(name) for name in (*ASYNC, *HTTP)), APP], {"repr"})


@pytest.fixture(scope="module")
def binary(tmp_path_factory: pytest.TempPathFactory) -> Path:
    work = tmp_path_factory.mktemp("http")
    flags = [*driver.C_FLAGS, *driver.SANITIZE_FLAGS, "-DTT_COUNT_ALLOCS"]
    driver.compile_c(harness_source(), work / "server.c", flags, work / "server")
    return work / "server"


@pytest.fixture(scope="module")
def server(binary: Path) -> Iterator[Running]:
    running = Running.start(binary)
    yield running
    running.stop()


def ask(port: int, raw: bytes, head: bool = False) -> Reply:
    with Wire.open(port) as wire:
        wire.sock.sendall(raw)
        return wire.reply(head)


def alive(port: int) -> None:
    assert ask(port, GET).body == b"hello"


def encoded(pairs: list[tuple[str, str]]) -> bytes:
    return "".join(f"{key}={value}\n" for key, value in pairs).encode()


def cookie_parser(cookie_string: str) -> list[tuple[str, str]]:
    found: dict[str, str] = {}
    for chunk in cookie_string.split(";"):
        key, val = chunk.split("=", 1) if "=" in chunk else ("", chunk)
        key, val = key.strip(), val.strip()
        if key or val:
            found[key] = _unquote(val)
    return list(found.items())


def starlette_regex(pattern: str) -> re.Pattern[str] | None:
    try:
        return compile_path(pattern)[0]
    except (AssertionError, ValueError):
        return None


def expected_match(pattern: str, path: str) -> str:
    regex = starlette_regex(pattern)
    if regex is None:
        return "invalid"
    found = regex.match(unquote(path))
    return "none" if found is None else "match:" + "".join(f"{k}={v}|" for k, v in found.groupdict().items())


def expected_slashes(pattern: str, path: str) -> str:
    regex = starlette_regex(pattern)
    if regex is None:
        return "invalid"
    alternative = path.rstrip("/") if path.endswith("/") else path + "/"
    return alternative if path != "/" and regex.match(alternative) else "none"


def test_a_plain_request_gets_the_headers_uvicorn_adds_in_its_order(server: Running) -> None:
    reply = ask(server.port, GET)
    assert (reply.status, reply.body) == (200, b"hello")
    assert [key for key, _ in reply.headers] == ["date", "server", "content-type", "content-length"]
    assert reply.header("server") == "uvicorn"
    assert DATE.fullmatch(reply.header("date") or "")


def test_pipelined_requests_are_answered_in_order(server: Running) -> None:
    with Wire.open(server.port) as wire:
        wire.sock.sendall(b"".join(b"GET /path/%d HTTP/1.1\r\nHost: a\r\n\r\n" % n for n in range(5)))
        assert [wire.reply().body for _ in range(5)] == [b"/path/%d" % n for n in range(5)]


def test_header_names_are_lowercased_and_values_kept_for_heads_of_every_size_on_one_connection(server: Running) -> None:
    with Wire.open(server.port) as wire:
        for size in [10, 3000, 5, 70, 1500, 0, 20000]:
            pairs = [("Host", "a"), ("X-Mixed-CASE", "v" * size), ("ACCEPT", "*/*"), ("X-Latin", "\xe9t\xe9")]
            head = "".join(f"{key}: {value}\r\n" for key, value in pairs)
            wire.sock.sendall(b"GET /headers HTTP/1.1\r\n" + head.encode("latin-1") + b"\r\n")
            expected = "".join(f"{key.lower()}: {value}\n" for key, value in pairs)
            assert wire.reply().body == expected.encode("latin-1")


def test_a_decoded_path_and_a_plain_path_alternate_on_one_connection(server: Running) -> None:
    with Wire.open(server.port) as wire:
        for target in ["/path/a%20b", "/path/ab", "/path/%E2%82%AC", "/path/", "/path/x+y", "/path/%FF", "/path/c"]:
            wire.sock.sendall(b"GET %s?k=v&a=%%20 HTTP/1.1\r\nHost: a\r\n\r\n" % target.encode())
            assert wire.reply().body == unquote(target, errors="replace").encode()


def test_a_kept_connection_wakes_for_the_next_request_after_it_waited(server: Running) -> None:
    with Wire.open(server.port) as wire:
        found = []
        for _ in range(3):
            time.sleep(0.05)
            wire.sock.sendall(GET)
            found.append(wire.reply().body)
    assert found == [b"hello"] * 3


def test_a_request_delivered_one_byte_at_a_time_is_the_same_request(server: Running) -> None:
    with Wire.open(server.port) as wire:
        for n in range(len(FULL)):
            wire.sock.sendall(FULL[n : n + 1])
        assert wire.reply().body == b"hello world"
        wire.sock.sendall(GET)
        assert wire.reply().body == b"hello"


def test_chunked_request_bodies_may_carry_extensions_and_trailers(server: Running) -> None:
    raw = CHUNKED.replace(b"5\r\nhello\r\n0\r\n\r\n", b"5;ext=1\r\nhello\r\n6\r\n world\r\n0\r\nX-Trailer: 1\r\n\r\n")
    assert ask(server.port, raw).body == b"hello world"


@pytest.mark.parametrize("raw", list(INVALID.values()), ids=list(INVALID))
def test_a_request_that_could_be_smuggled_gets_the_400_answer_and_the_connection_closes(
    server: Running, raw: bytes
) -> None:
    with Wire.open(server.port) as wire:
        wire.sock.sendall(raw)
        reply = wire.reply()
        assert (reply.status, reply.body) == (400, b"Invalid HTTP request received.")
        assert reply.header("connection") == "close"
        assert wire.sock.recv(1) == b""
    alive(server.port)


def test_an_oversized_head_and_too_many_headers_get_431(server: Running) -> None:
    assert ask(server.port, b"GET / HTTP/1.1\r\nHost: a\r\nX: " + b"a" * 70000 + b"\r\n\r\n").status == 431
    many = b"".join(b"X-%d: 1\r\n" % n for n in range(101))
    assert ask(server.port, b"GET / HTTP/1.1\r\nHost: a\r\n" + many + b"\r\n").status == 431
    alive(server.port)


def test_a_declared_body_over_the_limit_gets_413(server: Running) -> None:
    assert ask(server.port, b"POST /echo HTTP/1.1\r\nHost: a\r\nContent-Length: 99999999999\r\n\r\n").status == 413
    alive(server.port)


def test_expect_100_continue_is_answered_before_the_body_is_read(server: Running) -> None:
    with Wire.open(server.port) as wire:
        wire.sock.sendall(b"POST /echo HTTP/1.1\r\nHost: a\r\nExpect: 100-continue\r\nContent-Length: 5\r\n\r\n")
        assert wire.reply().status == 100
        wire.sock.sendall(b"hello")
        assert wire.reply().body == b"hello"


def test_head_answers_without_a_body_and_keeps_the_connection_in_step(server: Running) -> None:
    with Wire.open(server.port) as wire:
        wire.sock.sendall(b"HEAD / HTTP/1.1\r\nHost: a\r\n\r\n" + GET)
        head = wire.reply(head=True)
        assert (head.status, head.header("content-length"), head.body) == (200, "5", b"")
        assert wire.reply().body == b"hello"


@pytest.mark.parametrize("raw", [b"GET / HTTP/1.1\r\nHost: a\r\nConnection: close\r\n\r\n", b"GET / HTTP/1.0\r\n\r\n"])
def test_connection_close_and_http_1_0_end_the_connection_after_the_answer(server: Running, raw: bytes) -> None:
    with Wire.open(server.port) as wire:
        wire.sock.sendall(raw)
        assert wire.reply().body == b"hello"
        assert wire.closed()


def test_a_response_without_a_length_is_chunked_as_uvicorn_does(server: Running) -> None:
    for path, body in [("/nolen", b"nolen"), ("/chunked", b"chunked-body")]:
        reply = ask(server.port, b"GET %s HTTP/1.1\r\nHost: a\r\n\r\n" % path.encode())
        assert (reply.header("transfer-encoding"), reply.header("content-length"), reply.body) == (
            "chunked",
            None,
            body,
        )


def everything(port: int, raw: bytes) -> bytes:
    with Wire.open(port) as wire:
        wire.sock.sendall(raw)
        while wire.fill():
            pass
        return wire.buf


def test_a_chunked_response_to_http_1_0_is_the_plain_body(server: Running) -> None:
    head, _, body = everything(server.port, b"GET /chunked HTTP/1.0\r\n\r\n").partition(b"\r\n\r\n")
    assert b"transfer-encoding" not in head.lower() and head.endswith(b"Connection: close")
    assert body == b"chunked-body"


def test_a_repeated_length_is_sent_once_and_close_among_other_tokens_closes(server: Running) -> None:
    head, _, body = everything(server.port, b"GET /repeat HTTP/1.1\r\nHost: a\r\n\r\n").partition(b"\r\n\r\n")
    assert (head.count(b"content-length: 3"), head.count(b"onnection: "), body) == (1, 1, b"abc")


def test_an_absolute_target_is_a_path_no_route_has(server: Running) -> None:
    assert ask(server.port, b"GET http://a/path/x HTTP/1.1\r\nHost: a\r\n\r\n").status == 404


@pytest.mark.parametrize("path", ["/inject", "/mismatch", "/conflict"])
def test_a_bad_response_becomes_a_500_and_cannot_inject_headers(server: Running, path: str) -> None:
    reply = ask(server.port, b"GET %s HTTP/1.1\r\nHost: a\r\n\r\n" % path.encode())
    assert (reply.status, reply.body) == (500, b"Internal Server Error")
    assert reply.header("x-evil") is None and reply.header("connection") == "close"
    alive(server.port)


def test_large_bodies_go_both_ways(server: Running) -> None:
    body = random.Random(3).randbytes(5 << 20)
    assert (
        ask(server.port, b"POST /echo HTTP/1.1\r\nHost: a\r\nContent-Length: %d\r\n\r\n" % len(body) + body).body
        == body
    )
    assert len(ask(server.port, b"GET /big HTTP/1.1\r\nHost: a\r\n\r\n").body) == 3 << 20


@pytest.mark.parametrize("path", PATHS)
def test_paths_are_decoded_as_urllib_does(server: Running, path: str) -> None:
    assert (
        ask(server.port, b"GET %s?x=1 HTTP/1.1\r\nHost: a\r\n\r\n" % path.encode()).body
        == unquote(path, errors="replace").encode()
    )


@pytest.mark.parametrize("query", QUERIES)
def test_query_pairs_are_parsed_as_parse_qsl_does(server: Running, query: str) -> None:
    reply = ask(server.port, b"GET /q?%s HTTP/1.1\r\nHost: a\r\n\r\n" % query.encode())
    assert reply.body == encoded(parse_qsl(query, keep_blank_values=True))


@pytest.mark.parametrize("value", COOKIES)
def test_cookies_are_parsed_as_starlette_does(server: Running, value: bytes) -> None:
    reply = ask(server.port, b"GET /c HTTP/1.1\r\nHost: a\r\nCookie: " + value + b"\r\n\r\n")
    assert reply.body == encoded(cookie_parser(value.strip(b" \t").decode("latin-1")))


def test_thousands_of_cookies_are_parsed_in_a_moment(server: Running) -> None:
    value = ";".join(f"{n % 5000:x}={n:x}" for n in range(8000)).encode()
    start = time.monotonic()
    replies = [
        ask(server.port, b"GET /c HTTP/1.1\r\nHost: a\r\nCookie: " + value[:60000] + b"\r\n\r\n") for _ in range(10)
    ]
    assert time.monotonic() - start < 1
    assert {reply.body for reply in replies} == {encoded(cookie_parser(value[:60000].decode()))}


def test_a_long_path_is_matched_in_a_moment(server: Running) -> None:
    raw = b"GET /m/items/%s HTTP/1.1\r\nHost: a\r\nX-Pattern: /items/{id}/edit\r\n\r\n" % (b"a" * 60000)
    start = time.monotonic()
    assert ask(server.port, raw).body == b"none"
    assert time.monotonic() - start < 1


@pytest.mark.parametrize(("pattern", "path"), ROUTES)
def test_route_patterns_match_as_starlette_compiles_them(server: Running, pattern: str, path: str) -> None:
    raw = b"GET /m%s HTTP/1.1\r\nHost: a\r\nX-Pattern: %s\r\n\r\n" % (quote(path, safe="/%").encode(), pattern.encode())
    assert ask(server.port, raw).body.decode() == expected_match(pattern, path)


@pytest.mark.parametrize(("pattern", "path"), SLASHES)
def test_redirect_slashes_picks_the_path_starlette_redirects_to(server: Running, pattern: str, path: str) -> None:
    raw = b"GET /r%s HTTP/1.1\r\nHost: a\r\nX-Pattern: %s\r\n\r\n" % (path.encode(), pattern.encode())
    assert ask(server.port, raw).body.decode() == expected_slashes(pattern, path)


def test_a_connection_with_many_requests_leaves_turns_to_the_others(server: Running) -> None:
    count = b"GET /count HTTP/1.1\r\nHost: a\r\n\r\n"
    with Wire.open(server.port) as busy, Wire.open(server.port) as other, Wire.open(server.port) as blocker:
        first = int(ask(server.port, count).body)
        blocker.sock.sendall(count.replace(b"/count", b"/block"))
        time.sleep(0.1)
        busy.sock.sendall(count * 1500)
        other.sock.sendall(count)
        assert int(other.reply().body) - first < 750
        assert [int(busy.reply().body) for _ in range(1500)][-1] == first + 1501


def test_a_slow_reader_of_a_long_stream_does_not_make_the_buffer_grow(server: Running) -> None:
    sock = socket.socket()
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 8192)
    sock.settimeout(10)
    sock.connect(("127.0.0.1", server.port))
    with Wire(sock) as wire:
        sock.sendall(b"GET /flood HTTP/1.1\r\nHost: a\r\n\r\n")
        got = 0
        while got < 3 << 20:
            part = sock.recv(16384)
            assert part
            got += len(part)
            time.sleep(0.0005)
        assert int(ask(server.port, b"GET /cap HTTP/1.1\r\nHost: a\r\n\r\n").body) < 1 << 20
        while not wire.buf.endswith(b"0\r\n\r\n"):
            wire.buf = wire.buf[-8:]
            assert wire.fill()


def test_many_connections_in_the_middle_of_a_request_are_served_together(server: Running) -> None:
    wires = [Wire.open(server.port) for _ in range(60)]
    try:
        for wire in wires:
            wire.sock.sendall(b"GET / HTTP/1.1\r\nHost: a\r\n")
        for wire in wires:
            wire.sock.sendall(b"\r\n")
        assert [wire.reply().body for wire in wires] == [b"hello"] * 60
    finally:
        for wire in wires:
            wire.sock.close()


@pytest.mark.parametrize("raw", [FULL, CHUNKED])
def test_a_client_that_vanishes_at_any_byte_leaves_the_server_serving(server: Running, raw: bytes) -> None:
    for cut in range(len(raw) + 1):
        sock = socket.create_connection(("127.0.0.1", server.port), timeout=10)
        sock.sendall(raw[:cut])
        if cut % 2:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        sock.close()
    alive(server.port)


def test_a_client_that_leaves_a_running_request_does_not_stop_the_answer(server: Running) -> None:
    sock = socket.create_connection(("127.0.0.1", server.port), timeout=10)
    sock.sendall(b"GET /slow HTTP/1.1\r\nHost: a\r\n\r\n")
    sock.close()
    time.sleep(0.6)
    alive(server.port)


def damaged(rng: random.Random, raw: bytes) -> bytes:
    data = bytearray(raw)
    for _ in range(rng.randint(1, 4)):
        at = rng.randrange(len(data))
        kind = rng.randrange(4)
        if kind == 0:
            data[at] = rng.randrange(256)
        elif kind == 1:
            del data[at : at + rng.randint(1, 5)]
        elif kind == 2:
            data[at:at] = data[at : at + rng.randint(1, 8)]
        else:
            data[at:at] = rng.randbytes(rng.randint(1, 4))
    return bytes(data)


def test_random_damage_to_a_request_never_stops_the_server(server: Running) -> None:
    rng = random.Random(1234)
    base = [FULL, CHUNKED, b"GET /q?a=1&b=%FF HTTP/1.1\r\nCookie: a=1\r\nHost: a\r\n\r\n"]
    for n in range(200):
        with Wire.open(server.port) as wire:
            wire.sock.sendall(damaged(rng, base[n % 3]))
            wire.sock.shutdown(socket.SHUT_WR)
            while wire.fill():
                pass
            assert wire.buf == b"" or wire.buf.startswith(b"HTTP/1.1 ")
            assert all(int(status) in STATUSES for status in re.findall(rb"^HTTP/1\.1 (\d+) ", wire.buf, re.MULTILINE))
    alive(server.port)


def test_an_idle_connection_is_closed_after_five_seconds(server: Running) -> None:
    with Wire.open(server.port) as wire:
        started = time.monotonic()
        wire.sock.settimeout(10)
        assert wire.sock.recv(1) == b""
        assert 4.5 <= time.monotonic() - started < 7


def test_start_up_access_and_shutdown_lines_are_printed_as_uvicorn_prints_them(binary: Path) -> None:
    running = Running.start(binary, "log")
    assert running.proc.stdout is not None
    with Wire.open(running.port) as wire:
        wire.sock.sendall(b"GET /path/a%20b?x=1 HTTP/1.1\r\nHost: a\r\nConnection: close\r\n\r\n")
        while wire.fill():
            pass
    line = running.proc.stdout.readline()
    assert re.fullmatch(r'INFO:     127\.0\.0\.1:\d+ - "GET /path/a%20b\?x=1 HTTP/1\.1" 200 OK\n', line)
    err = running.stop()
    expected = [
        r"INFO:     Started server process \[\d+\]",
        r"INFO:     Waiting for application startup\.",
        r"INFO:     Application startup complete\.",
        r"INFO:     Uvicorn running on http://127\.0\.0\.1:\d+ \(Press CTRL\+C to quit\)",
        r"INFO:     Shutting down",
        r"INFO:     Waiting for application shutdown\.",
        r"INFO:     Application shutdown complete\.",
        r"INFO:     Finished server process \[\d+\]",
    ]
    assert len(err.splitlines()) == len(expected)
    assert all(re.fullmatch(pattern, got) for pattern, got in zip(expected, err.splitlines(), strict=True))


def test_stopping_finishes_a_running_request_and_refuses_new_ones(binary: Path) -> None:
    running = Running.start(binary)
    with Wire.open(running.port) as busy, Wire.open(running.port) as idle:
        busy.sock.sendall(b"GET /slow HTTP/1.1\r\nHost: a\r\n\r\n")
        time.sleep(0.1)
        running.proc.send_signal(signal.SIGTERM)
        assert busy.reply().body == b"slow"
        assert idle.closed()
    time.sleep(0.2)
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", running.port), timeout=2)
    running.finish()
