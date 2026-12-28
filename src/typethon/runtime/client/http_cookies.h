#include <time.h>

typedef struct {
    const char *ptr;
    int64_t len;
} tt_net_text;

typedef struct tt_net_cookie tt_net_cookie;
struct tt_net_cookie {
    char *name, *value, *domain, *path;
    int64_t expires;
    bool secure;
    tt_net_cookie *next;
};

typedef struct {
    tt_net_text domain, path, age;
    int64_t expires;
    bool secure, bad;
} tt_net_attributes;

static char *tt_net_packed(const char *p, int64_t n) {
    tt_net_buf out = {NULL, 0, 0};
    for (int64_t i = 0; i < n; i++) {
        const char *at = memchr("\0\n\x01\x02", p[i], 4);
        if (at != NULL) tt_net_put(&out, "\x01", 1);
        tt_net_put(&out, at != NULL ? &"0n12"[at - "\0\n\x01\x02"] : p + i, 1);
    }
    return tt_net_take_text(&out);
}

static void tt_net_put_unpacked(tt_net_buf *out, const char *p, int64_t n) {
    for (int64_t i = 0; i < n; i++) {
        const char *at = p[i] == '\x01' && i + 1 < n ? strchr("0n12c", p[i + 1]) : NULL;
        tt_net_put(out, at != NULL ? &"\0\n\x01\x02:"[at - "0n12c"] : p + i, 1);
        i += at != NULL;
    }
}

static tt_net_cookie *tt_net_cookie_new(char *name, char *value, char *domain, char *path) {
    tt_net_cookie *c = tt_alloc(sizeof(tt_net_cookie));
    *c = (tt_net_cookie){name, value, domain, path, -1, false, NULL};
    return c;
}

static void tt_net_cookie_free(tt_net_cookie *c) {
    tt_free(c->name);
    tt_free(c->value);
    tt_free(c->domain);
    tt_free(c->path);
    tt_free(c);
}

static void tt_net_cookies_free(tt_net_cookie *jar) {
    while (jar != NULL) {
        tt_net_cookie *gone = jar;
        jar = gone->next;
        tt_net_cookie_free(gone);
    }
}

static void tt_net_cookie_put(tt_net_cookie **jar, tt_net_cookie *made, bool keep) {
    tt_net_cookie **at = jar, **sited = NULL, **filed = NULL;
    while (*at != NULL) {
        tt_net_cookie *old = *at;
        bool site = strcmp(old->domain, made->domain) == 0;
        bool folder = site && strcmp(old->path, made->path) == 0;
        if (folder && strcmp(old->name, made->name) == 0) {
            *at = old->next;
            tt_net_cookie_free(old);
            filed = at;
            break;
        }
        at = &old->next;
        if (site) sited = at;
        if (folder) filed = at;
    }
    if (!keep) {
        tt_net_cookie_free(made);
        return;
    }
    if (filed != NULL) at = filed;
    else if (sited != NULL) at = sited;
    made->next = *at;
    *at = made;
}

static tt_net_text tt_net_trim(const char *p, int64_t n) {
    while (n > 0 && tt_isspace((unsigned char)p[0])) p++, n--;
    while (n > 0 && tt_isspace((unsigned char)p[n - 1])) n--;
    return (tt_net_text){p, n};
}

static tt_net_text tt_net_attribute(const char *p, int64_t n, tt_net_text *value) {
    const char *equals = n > 0 ? memchr(p, '=', (size_t)n) : NULL;
    *value = equals != NULL ? tt_net_trim(equals + 1, p + n - equals - 1) : (tt_net_text){NULL, 0};
    return tt_net_trim(p, equals != NULL ? equals - p : n);
}

static bool tt_net_named(tt_net_text word, const char *name) {
    return word.len == (int64_t)strlen(name) && strncasecmp(word.ptr, name, (size_t)word.len) == 0;
}

static int64_t tt_net_days(int64_t year, int month, int day) {
    int64_t y = month <= 2 ? year - 1 : year;
    int64_t era = y / 400, rest = y % 400;
    int64_t since = (153 * (month + (month > 2 ? -3 : 9)) + 2) / 5 + day - 1;
    return era * 146097 + rest * 365 + rest / 4 - rest / 100 + since - 719468;
}

static int tt_net_month(const char *word) {
    static const char names[] = "janfebmaraprmayjunjulaugsepoctnovdec";
    for (int i = 0; i < 12; i++) {
        if (strncmp(word, names + i * 3, 3) == 0) return i + 1;
    }
    return -1;
}

static int64_t tt_net_date_word(tt_net_text text, int64_t at, char *word, size_t room) {
    size_t size = 0;
    while (at < text.len && !tt_isalnum((unsigned char)text.ptr[at])) at++;
    for (; at < text.len && (tt_isalnum((unsigned char)text.ptr[at]) || text.ptr[at] == ':'); at++) {
        if (size + 1 < room) word[size++] = (char)tt_tolower((unsigned char)text.ptr[at]);
    }
    word[size] = 0;
    return at;
}

static int64_t tt_net_date(tt_net_text text) {
    int hour = -1, minute = 0, second = 0, day = -1, month = -1, year = -1;
    char word[32];
    for (int64_t at = 0; at < text.len;) {
        at = tt_net_date_word(text, at, word, sizeof word);
        size_t digits = strspn(word, "0123456789");
        int h = 0, m = 0, s = 0;
        if (hour < 0 && sscanf(word, "%2d:%2d:%2d", &h, &m, &s) == 3) hour = h, minute = m, second = s;
        else if (day < 0 && (digits == 1 || digits == 2)) day = atoi(word);
        else if (month < 0 && digits == 0) month = tt_net_month(word);
        else if (year < 0 && digits >= 2 && digits <= 4) year = atoi(word);
    }
    if (year >= 0 && year < 100) year += year < 70 ? 2000 : 1900;
    bool dated = year >= 1601 && month > 0 && day >= 1 && day <= 31;
    if (!dated || hour < 0 || hour > 23 || minute > 59 || second > 61) return -1;
    int64_t made = tt_net_days(year, month, day) * 86400 + hour * 3600 + minute * 60 + second;
    return made > 0 ? made : 0;
}

static void tt_net_attribute_read(tt_net_attributes *a, const char *p, int64_t n) {
    tt_net_text value;
    tt_net_text key = tt_net_attribute(p, n, &value);
    if (tt_net_named(key, "domain") && a->domain.ptr == NULL) {
        a->domain = value;
        a->bad |= value.ptr == NULL;
    } else if (tt_net_named(key, "path") && a->path.ptr == NULL) {
        a->path = value;
        a->bad |= value.ptr == NULL;
    } else if (tt_net_named(key, "max-age")) {
        a->age = value;
        a->bad |= value.len == 0;
    } else if (tt_net_named(key, "expires") && a->expires < 0) {
        a->expires = tt_net_date(value);
    } else if (tt_net_named(key, "secure")) {
        a->secure = true;
    }
}

static bool tt_net_cookie_until(tt_net_attributes *a, int64_t now) {
    if (a->age.len == 0) return true;
    int64_t at = a->age.ptr[0] == '-' || a->age.ptr[0] == '+' ? 1 : 0;
    int64_t total = 0;
    if (at == a->age.len) return false;
    for (; at < a->age.len; at++) {
        if (!tt_isdigit((unsigned char)a->age.ptr[at])) return false;
        if (total < (int64_t)1 << 40) total = total * 10 + (a->age.ptr[at] - '0');
    }
    a->expires = a->age.ptr[0] == '-' ? 0 : now + total;
    return true;
}

static char *tt_net_effective(const char *host) {
    tt_net_buf out = {NULL, 0, 0};
    tt_net_put_text(&out, host);
    if (strchr(host, '.') == NULL) tt_net_put_text(&out, ".local");
    return tt_net_take_text(&out);
}

static bool tt_net_domain_matches(const char *host, const char *domain) {
    if (domain[0] == 0) return true;
    if (domain[0] == '.') domain++;
    size_t n = strlen(host), m = strlen(domain);
    if (m == 0 || n < m || strcmp(host + n - m, domain) != 0) return false;
    return n == m || host[n - m - 1] == '.';
}

static bool tt_net_domain_allowed(const char *host, const char *domain) {
    size_t n = strlen(host);
    bool local = n >= 6 && strcmp(host + n - 6, ".local") == 0;
    if (strchr(domain + 1, '.') != NULL) return tt_net_domain_matches(host, domain);
    if (!local) return false;
    char *whole = tt_net_effective(domain + 1);
    bool same = tt_net_domain_matches(host, whole) || tt_net_domain_matches(host, domain);
    tt_free(whole);
    return same;
}

static char *tt_net_cookie_domain(tt_net_text given, const char *host) {
    if (given.ptr == NULL) return tt_net_dup_text(host);
    tt_net_buf out = {NULL, 0, 0};
    if (given.len == 0 || given.ptr[0] != '.') tt_net_put(&out, ".", 1);
    tt_net_put(&out, given.ptr, given.len);
    char *domain = tt_net_take_text(&out);
    for (char *c = domain; *c; c++) *c = (char)tt_tolower((unsigned char)*c);
    return domain;
}

static int64_t tt_net_folder(const char *target) {
    int64_t last = 0;
    for (int64_t i = 0; target[i] != 0 && target[i] != '?'; i++) {
        if (target[i] == '/') last = i;
    }
    return last;
}

static char *tt_net_cookie_escaped(const char *p, int64_t n) {
    tt_net_buf out = {NULL, 0, 0};
    tt_net_quote(&out, p, n, "\"#<>?[\\]^`{|}");
    return tt_net_take_text(&out);
}

static char *tt_net_page_of(const char *target) {
    return tt_net_cookie_escaped(target, (int64_t)strcspn(target, "?"));
}

static char *tt_net_cookie_path(tt_net_text given, const char *page) {
    if (given.len > 0) return tt_net_cookie_escaped(given.ptr, given.len);
    int64_t size = tt_net_folder(page);
    return size > 0 ? tt_net_dup(page, size) : tt_net_dup_text("/");
}

static void tt_net_cookie_read(tt_net_cookie **jar, tt_net_text line, const char *host, const char *page) {
    tt_net_attributes a = {{NULL, 0}, {NULL, 0}, {NULL, 0}, -1, false, false};
    tt_net_text name = {NULL, 0}, value = {NULL, 0};
    int64_t at = 0;
    for (int part = 0; at <= line.len; part++) {
        int64_t end = at;
        while (end < line.len && line.ptr[end] != ';') end++;
        if (part == 0) name = tt_net_attribute(line.ptr, end, &value);
        else tt_net_attribute_read(&a, line.ptr + at, end - at);
        at = end + 1;
    }
    int64_t now = (int64_t)time(NULL);
    if (name.len == 0 || a.bad || !tt_net_cookie_until(&a, now)) return;
    char *domain = tt_net_cookie_domain(a.domain, host);
    char *text = value.ptr != NULL ? tt_net_packed(value.ptr, value.len) : NULL;
    char *path = tt_net_cookie_path(a.path, page);
    tt_net_cookie *made = tt_net_cookie_new(tt_net_packed(name.ptr, name.len), text, domain, path);
    made->secure = a.secure;
    made->expires = a.expires;
    if (a.domain.ptr != NULL && !tt_net_domain_allowed(host, domain)) tt_net_cookie_free(made);
    else tt_net_cookie_put(jar, made, a.expires < 0 || a.expires > now);
}

static void tt_net_cookies_read(tt_net_cookie **jar, const char *blob, const char *host, const char *target) {
    char *full = tt_net_effective(host);
    char *page = tt_net_page_of(target);
    const char *found = NULL;
    int64_t size = 0;
    while (tt_net_find_header(blob, "set-cookie", &found, &size)) {
        tt_net_cookie_read(jar, (tt_net_text){found, size}, full, page);
        blob = found + size;
    }
    tt_free(full);
    tt_free(page);
}

static tt_net_cookie *tt_net_cookie_given(const char *p, int64_t n) {
    const char *equals = memchr(p, '=', (size_t)n);
    int64_t name = equals != NULL ? equals - p : n;
    char *value = equals != NULL ? tt_net_dup(equals + 1, n - name - 1) : NULL;
    char *domain = tt_net_dup_text(""), *path = tt_net_dup_text("/");
    return tt_net_cookie_new(tt_net_dup(p, name), value, domain, path);
}

static void tt_net_cookies_add(tt_net_cookie **jar, const tt_str *lines) {
    for (int64_t at = 0; at < lines->len;) {
        const char *start = lines->ptr + at;
        const char *end = memchr(start, '\n', (size_t)(lines->len - at));
        int64_t size = end != NULL ? end - start : lines->len - at;
        if (size > 0) tt_net_cookie_put(jar, tt_net_cookie_given(start, size), true);
        at += size + 1;
    }
}

static tt_net_cookie *tt_net_cookies_copy(const tt_net_cookie *jar) {
    tt_net_cookie *all = NULL, **end = &all;
    for (; jar != NULL; jar = jar->next) {
        char *value = jar->value != NULL ? tt_net_dup_text(jar->value) : NULL;
        char *domain = tt_net_dup_text(jar->domain), *path = tt_net_dup_text(jar->path);
        *end = tt_net_cookie_new(tt_net_dup_text(jar->name), value, domain, path);
        (*end)->expires = jar->expires;
        (*end)->secure = jar->secure;
        end = &(*end)->next;
    }
    return all;
}

static bool tt_net_path_matches(const char *page, const char *path) {
    size_t n = strlen(page), m = strlen(path);
    if (n < m || strncmp(page, path, m) != 0) return false;
    return n == m || (m > 0 && path[m - 1] == '/') || page[m] == '/';
}

static void tt_net_cookies_keep(tt_net_cookie **jar, const char *host, const char *target, bool secure) {
    char *full = tt_net_effective(host);
    char *page = tt_net_page_of(target);
    int64_t now = (int64_t)time(NULL);
    while (*jar != NULL) {
        tt_net_cookie *c = *jar;
        bool fresh = (c->expires < 0 || c->expires > now) && (secure || !c->secure);
        if (fresh && tt_net_domain_matches(full, c->domain) && tt_net_path_matches(page, c->path)) {
            jar = &c->next;
        } else {
            *jar = c->next;
            tt_net_cookie_free(c);
        }
    }
    tt_free(full);
    tt_free(page);
}

static size_t tt_net_cookie_rank(const tt_net_cookie *c) {
    size_t dotted = c->domain[0] == '.';
    return (strlen(c->domain) - dotted) * 2 + 1 - dotted;
}

static bool tt_net_cookie_before(const tt_net_cookie *a, const tt_net_cookie *b, bool ranked) {
    size_t n = strlen(a->path), m = strlen(b->path);
    return n > m || (ranked && n == m && tt_net_cookie_rank(a) < tt_net_cookie_rank(b));
}

static void tt_net_cookies_write(tt_net_cookie *jar, bool ranked, tt_net_buf *out) {
    const char *joiner = "Cookie: ";
    while (jar != NULL) {
        tt_net_cookie **first = &jar;
        for (tt_net_cookie **at = &jar; *at != NULL; at = &(*at)->next) {
            if (tt_net_cookie_before(*at, *first, ranked)) first = at;
        }
        tt_net_cookie *c = *first;
        *first = c->next;
        tt_net_put_text(out, joiner);
        tt_net_put_unpacked(out, c->name, (int64_t)strlen(c->name));
        if (c->value != NULL) tt_net_put(out, "=", 1);
        if (c->value != NULL) tt_net_put_unpacked(out, c->value, (int64_t)strlen(c->value));
        tt_net_cookie_free(c);
        joiner = "; ";
    }
    if (joiner[0] == ';') tt_net_put(out, "\r\n", 2);
}
