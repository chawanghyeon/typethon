static bool tt_eml_empty(tt_eml *x) { return tt_eml_fail(x, "Address cannot be empty"); }

static bool tt_eml_whole_v4(tt_eml *x, tt_es s) {
    if (s.n == 0) return tt_eml_empty(x);
    int64_t parts = 1;
    for (int64_t i = 0; i < s.n; i++) parts += s.p[i] == '.';
    if (parts != 4) {
        tt_eml_text(&x->why, "Expected 4 octets in '");
        tt_eml_put_es(&x->why, s);
        tt_text_put(&x->why, "'", 1);
        return false;
    }
    int64_t from = 0;
    for (int64_t i = 0; i <= s.n; i++) {
        if (i < s.n && s.p[i] != '.') continue;
        tt_es octet = {s.p + from, i - from};
        const char *problem = NULL;
        char buf[64];
        int64_t value = 0;
        bool digits = octet.n > 0;
        for (int64_t j = 0; j < octet.n; j++) {
            digits = digits && octet.p[j] >= '0' && octet.p[j] <= '9';
            if (digits && j < 4) value = value * 10 + (int64_t)(octet.p[j] - '0');
        }
        bool named = true;
        if (octet.n == 0) {
            problem = "Empty octet not permitted";
            named = false;
        } else if (!digits) {
            problem = "Only decimal digits permitted in ";
        } else if (octet.n > 3) {
            problem = "At most 3 characters permitted in ";
        } else if (octet.n > 1 && octet.p[0] == '0') {
            problem = "Leading zeros are not permitted in ";
        } else if (value > 255) {
            snprintf(buf, sizeof buf, "Octet %lld (> 255) not permitted", (long long)value);
            problem = buf;
            named = false;
        }
        if (problem) {
            tt_eml_text(&x->why, problem);
            if (named) {
                tt_text_put(&x->why, "'", 1);
                tt_eml_put_es(&x->why, octet);
                tt_text_put(&x->why, "'", 1);
            }
            tt_eml_text(&x->why, " in '");
            tt_eml_put_es(&x->why, s);
            tt_text_put(&x->why, "'", 1);
            return false;
        }
        from = i + 1;
    }
    return true;
}

static bool tt_eml_hex_part(tt_es part) {
    for (int64_t i = 0; i < part.n; i++) {
        uint32_t c = part.p[i];
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F'))) return false;
    }
    return true;
}

static void tt_eml_in(tt_eml *x, tt_es s) {
    tt_eml_text(&x->why, " in '");
    tt_eml_put_es(&x->why, s);
    tt_text_put(&x->why, "'", 1);
}

static bool tt_eml_fail_in(tt_eml *x, const char *problem, tt_es s) {
    tt_eml_text(&x->why, problem);
    tt_eml_in(x, s);
    return false;
}

static bool tt_eml_hextets(tt_eml *x, const tt_es *parts, int64_t n, tt_es whole) {
    for (int64_t i = 0; i < n; i++) {
        if (!tt_eml_hex_part(parts[i])) {
            tt_eml_text(&x->why, "Only hex digits permitted in '");
            tt_eml_put_es(&x->why, parts[i]);
            tt_text_put(&x->why, "'", 1);
            tt_eml_in(x, whole);
            return false;
        }
        if (parts[i].n > 4) {
            tt_eml_text(&x->why, "At most 4 characters permitted in '");
            tt_eml_put_es(&x->why, parts[i]);
            tt_text_put(&x->why, "'", 1);
            tt_eml_in(x, whole);
            return false;
        }
    }
    return true;
}

static bool tt_eml_whole_v6(tt_eml *x, tt_es s) {
    if (s.n == 0) return tt_eml_empty(x);
    tt_es parts[20];
    int64_t count = 0, from = 0;
    tt_es last = s;
    for (int64_t i = 0; i <= s.n; i++) {
        if (i < s.n && s.p[i] != ':') continue;
        if (count < 20) parts[count] = (tt_es){s.p + from, i - from};
        last = (tt_es){s.p + from, i - from};
        count++;
        from = i + 1;
    }
    if (count < 3) return tt_eml_fail_in(x, "At least 3 parts expected", s);
    bool v4 = false;
    for (int64_t i = 0; i < last.n; i++) v4 = v4 || last.p[i] == '.';
    if (v4) {
        tt_text keep = x->why;
        x->why = (tt_text){0};
        bool ok = tt_eml_whole_v4(x, last);
        if (!ok) tt_eml_in(x, s);
        if (!ok) return false;
        tt_free(x->why.ptr);
        x->why = keep;
    }
    int64_t slots = count + (v4 ? 1 : 0);
    if (slots > 9 || count > 20) return tt_eml_fail_in(x, "At most 8 colons permitted", s);
    int64_t skip = -1;
    for (int64_t i = 1; i < count - 1; i++) {
        if (parts[i].n != 0) continue;
        if (skip >= 0) return tt_eml_fail_in(x, "At most one '::' permitted", s);
        skip = i;
    }
    bool open_end = !v4 && parts[count - 1].n == 0;
    if (skip >= 0) {
        int64_t hi = skip, lo = slots - skip - 1;
        if (parts[0].n == 0 && --hi) return tt_eml_fail_in(x, "Leading ':' only permitted as part of '::'", s);
        if (open_end && --lo) return tt_eml_fail_in(x, "Trailing ':' only permitted as part of '::'", s);
        if (8 - (hi + lo) < 1) return tt_eml_fail_in(x, "Expected at most 7 other parts with '::'", s);
    } else {
        if (slots != 8) return tt_eml_fail_in(x, "Exactly 8 parts expected without '::'", s);
        if (parts[0].n == 0) return tt_eml_fail_in(x, "Leading ':' only permitted as part of '::'", s);
        if (open_end) return tt_eml_fail_in(x, "Trailing ':' only permitted as part of '::'", s);
    }
    return tt_eml_hextets(x, parts, count - (v4 ? 1 : 0), s);
}

static bool tt_eml_literal(tt_eml *x, tt_es lit) {
    static const char *const allowed = "A bracketed IP address after the @-sign is not allowed here.";
    bool digits = lit.n > 0;
    for (int64_t i = 0; i < lit.n; i++) digits = digits && ((lit.p[i] >= '0' && lit.p[i] <= '9') || lit.p[i] == '.');
    if (digits) {
        if (tt_eml_whole_v4(x, lit)) return tt_eml_fail(x, allowed);
        tt_text reason = x->why;
        x->why = (tt_text){0};
        return tt_eml_wrapped(x, "The address in brackets after the @-sign is not valid: It is not an IPv4 address (", &reason, ") or is missing an address literal tag.");
    }
    bool tagged = lit.n >= 5 && (lit.p[0] | 32) == 'i' && (lit.p[1] | 32) == 'p' && (lit.p[2] | 32) == 'v' &&
                  lit.p[3] == '6' && lit.p[4] == ':';
    if (tagged) {
        tt_es rest = {lit.p + 5, lit.n - 5};
        bool scoped = false;
        for (int64_t i = 0; i < rest.n; i++) scoped = scoped || rest.p[i] == '%';
        if (scoped) return tt_eml_fail(x, "The IPv6 address in brackets after the @-sign is not valid (It has a zone index).");
        if (tt_eml_whole_v6(x, rest)) return tt_eml_fail(x, allowed);
        tt_text reason = x->why;
        x->why = (tt_text){0};
        return tt_eml_wrapped(x, "The IPv6 address in brackets after the @-sign is not valid (", &reason, ").");
    }
    bool colon = false;
    for (int64_t i = 0; i < lit.n; i++) colon = colon || lit.p[i] == ':';
    if (!colon) return tt_eml_fail(x, "The part after the @-sign in brackets is not an IPv4 address and has no address literal tag.");
    uint32_t *bad = tt_eml_cps(x, lit.n);
    int64_t k = 0;
    for (int64_t i = 0; i < lit.n; i++)
        if (!((lit.p[i] >= 0x21 && lit.p[i] <= 0xFA) || (lit.p[i] >= 0x5E && lit.p[i] <= 0x7E))) bad[k++] = lit.p[i];
    if (k) return tt_eml_fail_list(x, "The part after the @-sign contains invalid characters in brackets: ", bad, k, true);
    return tt_eml_fail(x, "The part after the @-sign contains an invalid address literal tag in brackets.");
}

static tt_es tt_eml_strip(tt_es s, bool lead, bool trail) {
    int64_t a = 0, b = s.n;
    while (lead && a < b && tt_eml_is_space(s.p[a])) a++;
    while (trail && b > a && tt_eml_is_space(s.p[b - 1])) b--;
    return (tt_es){s.p + a, b - a};
}

static bool tt_eml_name_char(uint32_t c) {
    return tt_eml_is_word(c) || (c > 0 && c < 0x80 && strchr(".!#$%&'*+-/=?^`{|}~", (int)c) != NULL);
}

static bool tt_eml_angle(tt_es s, int64_t at, tt_es *email) {
    while (at < s.n && tt_eml_is_space(s.p[at])) at++;
    if (at >= s.n || s.p[at] != '<') return false;
    int64_t end = s.n;
    while (end > at + 1 && tt_eml_is_space(s.p[end - 1])) end--;
    if (end - 1 <= at + 1 || s.p[end - 1] != '>') return false;
    *email = (tt_es){s.p + at + 1, end - 1 - (at + 1)};
    return true;
}

static bool tt_eml_pretty(tt_es s, tt_es *name, tt_es *email) {
    int64_t p = 0;
    while (p < s.n && tt_eml_is_space(s.p[p])) p++;
    if (p < s.n && s.p[p] == '"') {
        for (int64_t q = s.n - 1; q >= p + 2; q--) {
            if (s.p[q] != '"' || !tt_eml_angle(s, q + 1, email)) continue;
            *name = (tt_es){s.p + p + 1, q - p - 1};
            return true;
        }
        return false;
    }
    if (p < s.n && tt_eml_name_char(s.p[p])) {
        int64_t i = p, end = p;
        while (i < s.n) {
            if (tt_eml_name_char(s.p[i])) {
                i++;
                end = i;
                continue;
            }
            int64_t j = i;
            while (j < s.n && tt_eml_is_space(s.p[j])) j++;
            if (j == i || j >= s.n || !tt_eml_name_char(s.p[j])) break;
            i = j;
        }
        if (!tt_eml_angle(s, end, email)) return false;
        *name = (tt_es){s.p + p, end - p};
        return true;
    }
    *name = (tt_es){NULL, 0};
    return tt_eml_angle(s, p, email);
}

static bool tt_eml_special_split(tt_eml *x, tt_es text, bool angle, int64_t *at) {
    bool inside = false, escaped = false;
    int64_t i;
    for (i = 0; i < text.n; i++) {
        uint32_t c = text.p[i];
        if (c == '<' && i + 1 < text.n && text.p[i + 1] == 0x338) continue;
        if (inside) {
            if (c == '\\' && !escaped) {
                escaped = true;
            } else if (c == '"' && !escaped) {
                inside = false;
                escaped = false;
            } else {
                escaped = false;
            }
        } else if (c == '"') {
            inside = true;
        } else if (c == '@' || (angle && c == '<')) {
            break;
        }
    }
    if (i < text.n) {
        *at = i;
        return true;
    }
    for (int64_t j = 0; j < text.n; j++) {
        if (text.p[j] == 0xFF20)
            return tt_eml_fail(x, "The email address has the \"full-width\" at-sign (@) character instead of a regular at-sign.");
    }
    for (int64_t j = 0; j < text.n; j++) {
        if (text.p[j] == 0xFE6B)
            return tt_eml_fail(x, "The email address has the \"small commercial at\" character instead of a regular at-sign.");
    }
    return tt_eml_fail(x, "An email address must have an @-sign.");
}

static bool tt_eml_unquote(tt_eml *x, tt_es text, tt_es *value, bool *quoted) {
    uint32_t *out = tt_eml_cps(x, text.n);
    int64_t k = 0;
    bool escaped = false;
    *quoted = false;
    for (int64_t i = 0; i < text.n; i++) {
        uint32_t c = text.p[i];
        if (*quoted) {
            if (escaped) {
                out[k++] = c;
                escaped = false;
            } else if (c == '\\') {
                escaped = true;
            } else if (c == '"') {
                if (i != text.n - 1) {
                    tt_eml_text(&x->why, "Extra character(s) found after close quote: ");
                    for (int64_t j = i + 1; j < text.n; j++) {
                        if (j > i + 1) tt_text_put(&x->why, ", ", 2);
                        tt_eml_show(&x->why, text.p[j]);
                    }
                    return false;
                }
                break;
            } else {
                out[k++] = c;
            }
        } else if (i == 0 && c == '"') {
            *quoted = true;
        } else {
            out[k++] = c;
        }
    }
    *value = (tt_es){out, k};
    return true;
}

typedef struct {
    tt_es display, original, local, domain;
    bool has_display, quoted;
} tt_split;

static bool tt_eml_display(tt_eml *x, tt_es display, bool quoted) {
    if (!quoted) {
        uint32_t *bad = tt_eml_cps(x, display.n);
        int64_t k = 0;
        for (int64_t i = 0; i < display.n; i++) {
            uint32_t c = display.p[i];
            bool atext = c == '.' || tt_eml_atext(c);
            if ((!atext && c != ' ') || c == '.') bad[k++] = c;
        }
        if (k) return tt_eml_fail_list(x, "The display name contains invalid characters when not quoted: ", bad, k, true);
    }
    return tt_eml_unsafe(x, display, true);
}

static bool tt_eml_split(tt_eml *x, tt_es email, tt_split *r) {
    int64_t at;
    if (!tt_eml_special_split(x, email, true, &at)) return false;
    tt_es left = {email.p, at}, right = {email.p + at, email.n - at}, local, domain;
    r->has_display = right.p[0] == '<';
    if (r->has_display) {
        left = tt_eml_strip(left, false, true);
        tt_es display;
        bool shown;
        if (!tt_eml_unquote(x, left, &display, &shown)) return false;
        r->display = display;
        if (!tt_eml_display(x, display, shown)) return false;
        bool closed = false;
        for (int64_t i = 0; i < right.n; i++) closed = closed || right.p[i] == '>';
        if (!closed) return tt_eml_fail(x, "An open angle bracket at the start of the email address has to be followed by a close angle bracket at the end.");
        while (right.n > 0 && right.p[right.n - 1] == ' ') right.n--;
        if (right.p[right.n - 1] != '>') return tt_eml_fail(x, "There can't be anything after the email address.");
        tt_es spec = {right.p + 1, right.n - 2};
        if (!tt_eml_special_split(x, spec, false, &at)) return false;
        local = (tt_es){spec.p, at};
        domain = (tt_es){spec.p + at, spec.n - at};
    } else {
        local = left;
        domain = right;
    }
    if (domain.n > 0 && domain.p[0] == '@') domain = (tt_es){domain.p + 1, domain.n - 1};
    r->original = local;
    r->domain = domain;
    return tt_eml_unquote(x, local, &r->local, &r->quoted);
}

static bool tt_eml_length(tt_eml *x, tt_es addr, const char *because) {
    int64_t bytes = tt_eml_utf8_len(addr), diff = bytes - 254;
    if (diff <= 0) return true;
    const char *s = diff > 1 ? "s" : "";
    tt_eml_text(&x->why, "The email address is too long ");
    if (!because && addr.n == bytes) {
        tt_eml_putf(&x->why, "(%lld character%s too many)", (long long)(addr.n - 254), addr.n - 254 > 1 ? "s" : "");
    } else if (!because) {
        int64_t widest = 1;
        for (int64_t i = 0; i < addr.n; i++) {
            int64_t w = addr.p[i] < 0x80 ? 1 : addr.p[i] < 0x800 ? 2 : addr.p[i] < 0x10000 ? 3 : 4;
            if (w > widest) widest = w;
        }
        int64_t chars = diff / widest > 1 ? diff / widest : 1;
        if (chars == diff) tt_eml_putf(&x->why, "(%lld character%s too many)", (long long)diff, s);
        else tt_eml_putf(&x->why, "(%lld-%lld character%s too many)", (long long)chars, (long long)diff, s);
    } else {
        tt_eml_putf(&x->why, "%s (%lld byte%s too many)", because, (long long)diff, s);
    }
    tt_text_put(&x->why, ".", 1);
    return false;
}

static bool tt_eml_mailbox(tt_es local) {
    static const char *const names[] = {"info", "marketing", "sales", "support", "abuse", "noc", "security", "postmaster",
                                        "hostmaster", "usenet", "news", "webmaster", "www", "uucp", "ftp"};
    for (size_t m = 0; m < sizeof names / sizeof names[0]; m++)
        if (tt_eml_same(local, names[m], true)) return true;
    return false;
}

static bool tt_eml_composed(tt_eml *x, tt_split *r, bool *ascii) {
    tt_text text = {0};
    tt_eml_put_es(&text, r->local);
    tt_str given = tt_str_view(text.ptr, (int64_t)text.len), made = tt_ucd_normalize(&given, false, true, 0);
    bool same = made.len == given.len && memcmp(made.ptr, given.ptr, text.len) == 0;
    if (!same) r->local = tt_eml_decode(x, made.ptr, made.len);
    tt_drop_str(&made);
    tt_free(text.ptr);
    if (same) return true;
    tt_eml_text(&x->why, "After Unicode normalization: ");
    if (!tt_eml_local(x, r->local, r->quoted, ascii)) return false;
    x->why.len = 0;
    return true;
}

static bool tt_eml_address(tt_eml *x, tt_es email, tt_text *normalized, tt_text *name_out, tt_es *name_in) {
    tt_split r = {0};
    if (!tt_eml_split(x, email, &r)) return false;
    bool ascii;
    if (!tt_eml_local(x, r.local, r.quoted, &ascii) || (!ascii && !tt_eml_composed(x, &r, &ascii))) return false;
    if (r.quoted) return tt_eml_fail(x, "Quoting the part before the @-sign is not allowed here.");
    uint32_t *lowered = tt_eml_cps(x, r.local.n);
    for (int64_t i = 0; i < r.local.n; i++) lowered[i] = r.local.p[i];
    tt_es local = {lowered, r.local.n};
    if (ascii && tt_eml_mailbox(local))
        for (int64_t i = 0; i < local.n; i++) lowered[i] |= lowered[i] >= 'A' && lowered[i] <= 'Z' ? 32 : 0;
    tt_es ascii_domain, domain;
    if (r.domain.n == 0) return tt_eml_fail(x, "There must be something after the @-sign.");
    if (r.domain.p[0] == '[' && r.domain.p[r.domain.n - 1] == ']') return tt_eml_literal(x, (tt_es){r.domain.p + 1, r.domain.n - 2});
    if (!tt_eml_domain(x, r.domain, &ascii_domain, &domain)) return false;
    uint32_t *whole = tt_eml_cps(x, local.n + 1 + domain.n);
    int64_t k = 0;
    for (int64_t i = 0; i < local.n; i++) whole[k++] = local.p[i];
    whole[k++] = '@';
    for (int64_t i = 0; i < domain.n; i++) whole[k++] = domain.p[i];
    tt_es joined = {whole, k};
    uint32_t *original = tt_eml_cps(x, r.original.n + 1 + r.domain.n);
    int64_t m = 0;
    for (int64_t i = 0; i < r.original.n; i++) original[m++] = r.original.p[i];
    original[m++] = '@';
    for (int64_t i = 0; i < r.domain.n; i++) original[m++] = r.domain.p[i];
    uint32_t *wire = tt_eml_cps(x, local.n + 1 + ascii_domain.n);
    int64_t w = 0;
    for (int64_t i = 0; i < local.n; i++) wire[w++] = local.p[i];
    wire[w++] = '@';
    for (int64_t i = 0; i < ascii_domain.n; i++) wire[w++] = ascii_domain.p[i];
    if (!tt_eml_length(x, (tt_es){original, m}, NULL) || !tt_eml_length(x, joined, "after normalization") ||
        !tt_eml_length(x, (tt_es){wire, w}, "when the part after the @-sign is converted to IDNA ASCII"))
        return false;
    if (r.has_display) return tt_eml_fail(x, "A display name and angle brackets around the email address are not permitted here.");
    tt_eml_put_es(normalized, joined);
    if (name_in->n > 0) tt_eml_put_es(name_out, *name_in);
    else tt_eml_put_es(name_out, local);
    return true;
}

static bool tt_email_validate(const char *p, int64_t n, tt_text *normalized, tt_text *name, tt_text *why) {
    tt_eml x = {0};
    tt_es value = tt_eml_decode(&x, p, n), name_in = {NULL, 0}, email = value, group;
    bool ok;
    if (value.n > 2048) {
        ok = tt_eml_fail(&x, "Length must not exceed 2048 characters");
    } else {
        bool breaks = false;
        for (int64_t i = 0; i < value.n; i++) breaks = breaks || value.p[i] == '\r' || value.p[i] == '\n';
        if (breaks) {
            ok = tt_eml_fail(&x, "Carriage return and line feed characters are not allowed");
        } else {
            if (tt_eml_pretty(value, &name_in, &group)) email = group;
            ok = tt_eml_address(&x, tt_eml_strip(email, true, true), normalized, name, &name_in);
        }
    }
    if (!ok) {
        *why = x.why;
        x.why = (tt_text){0};
        tt_free(normalized->ptr);
        tt_free(name->ptr);
        *normalized = (tt_text){0};
        *name = (tt_text){0};
    }
    tt_eml_release(&x);
    return ok;
}

static tt_str tt_email_part(tt_str *text, int64_t part, int line) {
    (void)line;
    tt_text normalized = {0}, name = {0}, why = {0};
    bool ok = tt_email_validate(text->ptr, text->len, &normalized, &name, &why);
    tt_text *chosen = part == 0 ? &why : part == 1 ? &normalized : &name;
    tt_str result = chosen->len ? tt_str_new(chosen->ptr, (int64_t)chosen->len) : tt_no_str();
    tt_free(normalized.ptr);
    tt_free(name.ptr);
    tt_free(why.ptr);
    (void)ok;
    return result;
}

static bool tt_email_check(tt_json *node, tt_text *normalized, tt_text *name, tt_errors *e, const tt_loc *loc) {
    bool text = node->kind == TT_JSON_STR;
    if (!text) return tt_fail(e, loc, node, TT_ET_STRING);
    tt_text why = {0};
    if (tt_email_validate(node->ptr, node->len, normalized, name, &why)) return true;
    tt_text msg = {0}, ctx = {0};
    tt_eml_text(&msg, "value is not a valid email address: ");
    tt_text_put(&msg, why.ptr, why.len);
    tt_json_puts(&ctx, "{\"reason\":");
    tt_json_put_str(&ctx, why.ptr, (int64_t)why.len);
    tt_json_puts(&ctx, "}");
    tt_errors_add(e, "value_error", loc, tt_str_view(msg.ptr, (int64_t)msg.len), node, tt_str_view(ctx.ptr, (int64_t)ctx.len));
    tt_free(msg.ptr);
    tt_free(ctx.ptr);
    tt_free(why.ptr);
    return false;
}

static bool tt_email_read(tt_json *node, tt_str *out, tt_errors *e, const tt_loc *loc) {
    tt_text normalized = {0}, name = {0};
    if (!tt_email_check(node, &normalized, &name, e, loc)) return false;
    tt_free(name.ptr);
    *out = tt_text_str(&normalized);
    return true;
}

static bool tt_email_read_pair(tt_json *node, tt_str *name, tt_str *email, tt_errors *e, const tt_loc *loc) {
    tt_text normalized = {0}, shown = {0};
    if (!tt_email_check(node, &normalized, &shown, e, loc)) return false;
    *name = tt_text_str(&shown);
    *email = tt_text_str(&normalized);
    return true;
}

static void tt_email_write_pair(tt_text *out, tt_str *name, tt_str *email) {
    tt_text line = {0};
    bool quoted = name->len > 0 && memchr(name->ptr, '@', (size_t)name->len) != NULL;
    tt_eml_mark(&line, quoted);
    tt_text_put(&line, name->ptr, (size_t)name->len);
    tt_eml_mark(&line, quoted);
    tt_text_put(&line, " <", 2);
    tt_text_put(&line, email->ptr, (size_t)email->len);
    tt_text_put(&line, ">", 1);
    tt_json_put_str(out, line.ptr, (int64_t)line.len);
    tt_free(line.ptr);
}
