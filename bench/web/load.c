#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

enum { RESPONSE_MAX = 1 << 20, CONNS_MAX = 256 };

typedef struct {
    int fd;
    size_t sent, have;
    int64_t started;
    char *buf;
} conn;

static struct sockaddr_in server;
static char *request;
static size_t request_len, samples_len, samples_cap;
static int expected;
static int64_t errors, warm_end;
static uint32_t *samples;

static int64_t now_us(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * 1000000 + ts.tv_nsec / 1000;
}

static int dial(void) {
    int one = 1, fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0 || connect(fd, (struct sockaddr *)&server, sizeof server) != 0) {
        perror("connect");
        exit(2);
    }
    setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
    fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK);
    return fd;
}

static void begin(conn *c) {
    c->sent = c->have = 0;
    c->started = now_us();
}

static int push(conn *c) {
    while (c->sent < request_len) {
        ssize_t n = write(c->fd, request + c->sent, request_len - c->sent);
        if (n > 0) {
            c->sent += (size_t)n;
            continue;
        }
        if (n < 0 && errno == EINTR) continue;
        if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) return 0;
        return -1;
    }
    return 0;
}

static void fail(conn *c) {
    errors++;
    close(c->fd);
    c->fd = dial();
    begin(c);
}

static const char *field(const char *b, size_t head, const char *name) {
    size_t n = strlen(name);
    for (size_t i = 0; i + 2 + n <= head; i++)
        if (b[i] == '\r' && b[i + 1] == '\n' && strncasecmp(b + i + 2, name, n) == 0) return b + i + 2 + n;
    return NULL;
}

static int complete(conn *c) {
    const char *b = c->buf, *length;
    size_t i = 0;
    while (i + 3 < c->have && memcmp(b + i, "\r\n\r\n", 4) != 0) i++;
    if (i + 3 >= c->have) return 0;
    length = field(b, i + 2, "content-length:");
    if (length != NULL) return c->have >= i + 4 + (size_t)strtol(length, NULL, 10);
    if (field(b, i + 2, "transfer-encoding:") == NULL) return -1;
    return c->have >= i + 9 && memcmp(b + c->have - 5, "0\r\n\r\n", 5) == 0;
}

static int pull(conn *c) {
    ssize_t n = read(c->fd, c->buf + c->have, RESPONSE_MAX - c->have);
    if (n < 0) return errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR ? 0 : -1;
    if (n == 0) return -1;
    c->have += (size_t)n;
    c->buf[c->have] = 0;
    return complete(c);
}

static void record(int64_t us) {
    if (samples_len == samples_cap) {
        samples_cap = samples_cap ? samples_cap * 2 : 1 << 16;
        samples = realloc(samples, samples_cap * sizeof *samples);
        if (samples == NULL) exit(2);
    }
    samples[samples_len++] = (uint32_t)us;
}

static void finish(conn *c) {
    int64_t t = now_us();
    if (c->have > 12 && atoi(c->buf + 9) != expected) errors++;
    if (t >= warm_end) record(t - c->started);
    begin(c);
    if (push(c) < 0) fail(c);
}

static void serve(conn *c, short events) {
    int state;
    if (events == 0) return;
    if (c->sent < request_len) {
        if (push(c) < 0) fail(c);
        return;
    }
    state = pull(c);
    if (state < 0) fail(c);
    else if (state > 0) finish(c);
}

static int order(const void *a, const void *b) {
    uint32_t x = *(const uint32_t *)a, y = *(const uint32_t *)b;
    return x < y ? -1 : x > y;
}

static uint32_t percentile(int per_cent) {
    return samples_len ? samples[(samples_len - 1) * (size_t)per_cent / 100] : 0;
}

static char *slurp(const char *path, size_t *size) {
    FILE *f = fopen(path, "rb");
    char *data;
    long n;
    if (f == NULL) exit(2);
    fseek(f, 0, SEEK_END);
    n = ftell(f);
    fseek(f, 0, SEEK_SET);
    data = malloc((size_t)n + 1);
    if (data == NULL || fread(data, 1, (size_t)n, f) != (size_t)n) exit(2);
    fclose(f);
    *size = (size_t)n;
    return data;
}

int main(int argc, char **argv) {
    static conn conns[CONNS_MAX];
    struct pollfd pfds[CONNS_MAX];
    int count, port;
    int64_t start, end, last;
    if (argc != 8) {
        fputs("usage: load HOST PORT CONNECTIONS SECONDS WARMUP STATUS REQUEST_FILE\n", stderr);
        return 2;
    }
    signal(SIGPIPE, SIG_IGN);
    port = atoi(argv[2]);
    count = atoi(argv[3]);
    expected = atoi(argv[6]);
    if (count < 1 || count > CONNS_MAX) return 2;
    server.sin_family = AF_INET;
    server.sin_port = htons((uint16_t)port);
    if (inet_pton(AF_INET, argv[1], &server.sin_addr) != 1) return 2;
    request = slurp(argv[7], &request_len);
    for (int i = 0; i < count; i++) {
        conns[i].buf = malloc(RESPONSE_MAX + 1);
        if (conns[i].buf == NULL) return 2;
        conns[i].fd = dial();
        begin(&conns[i]);
        if (push(&conns[i]) < 0) fail(&conns[i]);
    }
    start = now_us();
    warm_end = start + (int64_t)(atof(argv[5]) * 1e6);
    end = warm_end + (int64_t)(atof(argv[4]) * 1e6);
    while ((last = now_us()) < end) {
        for (int i = 0; i < count; i++) {
            pfds[i].fd = conns[i].fd;
            pfds[i].events = conns[i].sent < request_len ? POLLOUT : POLLIN;
            pfds[i].revents = 0;
        }
        if (poll(pfds, (nfds_t)count, 100) < 0 && errno != EINTR) return 2;
        for (int i = 0; i < count; i++) serve(&conns[i], pfds[i].revents);
    }
    if (samples_len > 0) qsort(samples, samples_len, sizeof *samples, order);
    printf("%zu %lld %lld %u %u %u %u\n", samples_len, (long long)errors, (long long)(last - warm_end),
           percentile(50), percentile(90), percentile(99), percentile(100));
    return 0;
}
