#include <arpa/inet.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>

typedef struct {
    bool tried;
    void *lib;
    void *(*method)(void);
    void *(*ctx_new)(const void *);
    void (*ctx_free)(void *);
    long (*ctx_ctrl)(void *, int, long, void *);
    void (*ctx_verify)(void *, int, void *);
    int (*ctx_paths)(void *);
    int (*ctx_file)(void *, const char *, const char *);
    void *(*ssl_new)(void *);
    void (*ssl_free)(void *);
    int (*ssl_fd)(void *, int);
    int (*ssl_connect)(void *);
    int (*ssl_read)(void *, void *, int);
    int (*ssl_write)(void *, const void *, int);
    int (*ssl_shutdown)(void *);
    int (*ssl_error)(const void *, int);
    long (*ssl_ctrl)(void *, int, long, void *);
    int (*ssl_host)(void *, const char *);
    void *(*ssl_param)(void *);
    int (*param_ip)(void *, const char *);
    long (*ssl_verified)(const void *);
    const char *(*verify_text)(long);
    unsigned long (*err_get)(void);
    void (*err_clear)(void);
    void (*err_text)(unsigned long, char *, size_t);
    const char *(*err_reason)(unsigned long);
    int (*init)(unsigned long long, const void *);
} tt_hc_tls_api;

static tt_hc_tls_api tt_hc_tls;

enum { TT_HC_SSL_FAILED = 1, TT_HC_SSL_WANT_READ = 2, TT_HC_SSL_WANT_WRITE = 3, TT_HC_SSL_SYSCALL = 5, TT_HC_SSL_ZERO_RETURN = 6 };

static const char *const tt_hc_tls_libraries[] = {
#ifdef __APPLE__
    "/opt/homebrew/lib/libssl.dylib",
    "/opt/homebrew/opt/openssl@3/lib/libssl.dylib",
    "/usr/local/lib/libssl.dylib",
    "/usr/local/opt/openssl@3/lib/libssl.dylib",
    "libssl.3.dylib",
#else
    "libssl.so.3",
    "libssl.so.1.1",
    "libssl.so",
#endif
    NULL};

static const char *const tt_hc_tls_bundles[] = {
    "/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt", NULL};

#define TT_HC_SYM(field, name) (*(void **)&tt_hc_tls.field = dlsym(tt_hc_tls.lib, name))

static bool tt_hc_tls_symbols(void) {
    return TT_HC_SYM(method, "TLS_client_method") && TT_HC_SYM(ctx_new, "SSL_CTX_new") &&
           TT_HC_SYM(ctx_free, "SSL_CTX_free") && TT_HC_SYM(ctx_ctrl, "SSL_CTX_ctrl") &&
           TT_HC_SYM(ctx_verify, "SSL_CTX_set_verify") && TT_HC_SYM(ctx_paths, "SSL_CTX_set_default_verify_paths") &&
           TT_HC_SYM(ctx_file, "SSL_CTX_load_verify_locations") && TT_HC_SYM(ssl_new, "SSL_new") &&
           TT_HC_SYM(ssl_free, "SSL_free") && TT_HC_SYM(ssl_fd, "SSL_set_fd") &&
           TT_HC_SYM(ssl_connect, "SSL_connect") && TT_HC_SYM(ssl_read, "SSL_read") &&
           TT_HC_SYM(ssl_write, "SSL_write") && TT_HC_SYM(ssl_shutdown, "SSL_shutdown") &&
           TT_HC_SYM(ssl_error, "SSL_get_error") && TT_HC_SYM(ssl_ctrl, "SSL_ctrl") &&
           TT_HC_SYM(ssl_host, "SSL_set1_host") && TT_HC_SYM(ssl_param, "SSL_get0_param") &&
           TT_HC_SYM(param_ip, "X509_VERIFY_PARAM_set1_ip_asc") &&
           TT_HC_SYM(ssl_verified, "SSL_get_verify_result") &&
           TT_HC_SYM(verify_text, "X509_verify_cert_error_string") && TT_HC_SYM(err_get, "ERR_get_error") &&
           TT_HC_SYM(err_reason, "ERR_reason_error_string") &&
           TT_HC_SYM(err_clear, "ERR_clear_error") && TT_HC_SYM(err_text, "ERR_error_string_n") &&
           TT_HC_SYM(init, "OPENSSL_init_ssl");
}

static bool tt_hc_tls_load(void) {
    if (tt_hc_tls.tried) return tt_hc_tls.lib != NULL;
    tt_hc_tls.tried = true;
    for (int i = 0; tt_hc_tls_libraries[i] != NULL && tt_hc_tls.lib == NULL; i++) {
        tt_hc_tls.lib = dlopen(tt_hc_tls_libraries[i], RTLD_NOW | RTLD_LOCAL);
        if (tt_hc_tls.lib != NULL && !tt_hc_tls_symbols()) {
            dlclose(tt_hc_tls.lib);
            tt_hc_tls.lib = NULL;
        }
    }
    if (tt_hc_tls.lib != NULL) tt_hc_tls.init(0, NULL);
    return tt_hc_tls.lib != NULL;
}

static void *tt_hc_tls_context(bool verify, const char *trusted, char *why, size_t room) {
    if (!tt_hc_tls_load()) {
        snprintf(why, room, "https needs OpenSSL, and its libssl library could not be loaded");
        return NULL;
    }
    void *ctx = tt_hc_tls.ctx_new(tt_hc_tls.method());
    if (ctx == NULL) {
        snprintf(why, room, "[SSL] the TLS context could not be created");
        return NULL;
    }
    tt_hc_tls.ctx_ctrl(ctx, 33, 3, NULL);
    tt_hc_tls.ctx_ctrl(ctx, 123, 0x0303, NULL);
    tt_hc_tls.ctx_verify(ctx, verify ? 1 : 0, NULL);
    if (!verify) return ctx;
    if (trusted != NULL) {
        struct stat s;
        bool folder = stat(trusted, &s) == 0 && S_ISDIR(s.st_mode);
        if (tt_hc_tls.ctx_file(ctx, folder ? NULL : trusted, folder ? trusted : NULL)) return ctx;
        snprintf(why, room, "[X509: NO_CERTIFICATE_OR_CRL_FOUND] no certificate or crl found (_ssl.c:4149)");
        tt_hc_tls.ctx_free(ctx);
        return NULL;
    }
    tt_hc_tls.ctx_paths(ctx);
    if (getenv("SSL_CERT_FILE") != NULL || getenv("SSL_CERT_DIR") != NULL) return ctx;
    for (int i = 0; tt_hc_tls_bundles[i] != NULL; i++) {
        if (access(tt_hc_tls_bundles[i], R_OK) == 0) tt_hc_tls.ctx_file(ctx, tt_hc_tls_bundles[i], NULL);
    }
    return ctx;
}

static void tt_hc_tls_context_free(void *ctx) {
    if (ctx != NULL && tt_hc_tls.lib != NULL) tt_hc_tls.ctx_free(ctx);
}

static bool tt_hc_is_address(const char *host) {
    unsigned char raw[16];
    return inet_pton(AF_INET, host, raw) == 1 || inet_pton(AF_INET6, host, raw) == 1;
}

static void *tt_hc_tls_session(void *ctx, int fd, const char *host, bool verify) {
    void *ssl = tt_hc_tls.ssl_new(ctx);
    if (ssl == NULL) return NULL;
    tt_hc_tls.ssl_fd(ssl, fd);
    bool address = tt_hc_is_address(host);
    if (!address) tt_hc_tls.ssl_ctrl(ssl, 55, 0, (void *)host);
    if (!verify) return ssl;
    int named = address ? tt_hc_tls.param_ip(tt_hc_tls.ssl_param(ssl), host) : tt_hc_tls.ssl_host(ssl, host);
    if (named == 1) return ssl;
    tt_hc_tls.ssl_free(ssl);
    return NULL;
}


#define TT_HC_CUT "UNEXPECTED_EOF_WHILE_READING"

static void tt_hc_tls_said(unsigned long code, char *out, size_t room) {
    const char *why = tt_hc_tls.err_reason(code);
    char detail[160], name[80] = "";
    if (why == NULL) tt_hc_tls.err_text(code, detail, sizeof detail);
    for (size_t i = 0; why != NULL && i + 1 < sizeof name && why[i] != 0; i++)
        name[i] = (char)(why[i] == ' ' ? '_' : why[i] >= 'a' && why[i] <= 'z' ? why[i] - 32 : why[i]);
    if (strcmp(name, TT_HC_CUT) == 0) why = "EOF occurred in violation of protocol";
    if (why == NULL) snprintf(out, room, "[SSL] %s (_ssl.c:1006)", detail);
    else snprintf(out, room, "[SSL: %s] %s (_ssl.c:1006)", name, why);
}

static void tt_hc_tls_failed(char *out, size_t room) {
    unsigned long code = tt_hc_tls.err_get();
    if (code != 0) tt_hc_tls_said(code, out, room);
    if (strstr(out, TT_HC_CUT) != NULL) out[0] = 0;
}

static void tt_hc_tls_describe(void *ssl, char *out, size_t room) {
    long checked = tt_hc_tls.ssl_verified(ssl);
    snprintf(out, room, "[SSL] the TLS handshake failed (_ssl.c:1006)");
    if (checked == 0) {
        unsigned long failed = tt_hc_tls.err_get();
        if (failed != 0) tt_hc_tls_said(failed, out, room);
    } else {
        const char *why = tt_hc_tls.verify_text(checked);
        snprintf(out, room, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: %s (_ssl.c:1006)", why);
    }
}

static void tt_hc_tls_close(void *ssl) {
    if (ssl == NULL) return;
    tt_hc_tls.ssl_shutdown(ssl);
    tt_hc_tls.ssl_free(ssl);
}
