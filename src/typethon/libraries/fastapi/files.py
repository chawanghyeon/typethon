import mimetypes

LOOKUP = """
static const char *tt_mime_find(const char *const *keys, const char *const *values, int count, const char *key) {
    for (int i = 0; i < count; i++)
        if (strcmp(keys[i], key) == 0) return values[i];
    return NULL;
}

static bool tt_mime_lower(const char *p, size_t len, char *out, size_t room) {
    if (len >= room) return false;
    for (size_t i = 0; i < len; i++) out[i] = (char)tt_tolower((unsigned char)p[i]);
    out[len] = 0;
    return true;
}

static size_t tt_mime_dot(const char *p, size_t n) {
    size_t slash = 0, dot = n;
    bool seen_slash = false;
    for (size_t i = 0; i < n; i++) {
        if (p[i] == '/') { slash = i; seen_slash = true; }
        if (p[i] == '.') dot = i;
    }
    size_t first = seen_slash ? slash + 1 : 0;
    if (dot == n || (seen_slash && dot < slash)) return n;
    for (size_t i = first; i < dot; i++)
        if (p[i] != '.') return dot;
    return n;
}

static tt_str tt_web_mime_of(tt_str *name, int line) {
    (void)line;
    char buf[1100], ext[64];
    const char *text = name->ptr;
    int64_t size = name->len;
    for (int64_t i = 0; i < size && text[i] != '/'; i++)
        if (text[i] == ':' && i > 0) { text += i + 1; size -= i + 1; break; }
    if (size > 1000) return tt_no_str();
    memcpy(buf, text, (size_t)size);
    buf[size] = 0;
    size_t n = (size_t)size, d = tt_mime_dot(buf, n);
    for (int rounds = 0; rounds < 8; rounds++) {
        if (!tt_mime_lower(buf + d, n - d, ext, sizeof ext)) break;
        const char *replaced = tt_mime_find(tt_mime_suffix_keys, tt_mime_suffix_values, TT_MIME_SUFFIXES, ext);
        if (replaced == NULL || d + strlen(replaced) > 1000) break;
        strcpy(buf + d, replaced);
        n = d + strlen(replaced);
        d = tt_mime_dot(buf, n);
    }
    char exact[64] = {0};
    memcpy(exact, buf + d, n - d < sizeof exact ? n - d : sizeof exact - 1);
    if (tt_mime_find(tt_mime_encoding_keys, tt_mime_encoding_keys, TT_MIME_ENCODINGS, exact) != NULL) {
        n = d;
        d = tt_mime_dot(buf, n);
    }
    if (!tt_mime_lower(buf + d, n - d, ext, sizeof ext)) return tt_no_str();
    const char *found = tt_mime_find(tt_mime_type_keys, tt_mime_type_values, TT_MIME_TYPES, ext);
    return found == NULL ? tt_no_str() : tt_str_new(found, (int64_t)strlen(found));
}
"""


def quoted(text: str) -> str:
    assert text.isascii() and text.isprintable()
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def table(name: str, count: str, pairs: list[tuple[str, str]]) -> list[str]:
    keys = ", ".join(quoted(k) for k, _ in pairs)
    values = ", ".join(quoted(v) for _, v in pairs)
    return [
        f"enum {{ {count} = {len(pairs)} }};",
        f"static const char *const tt_mime_{name}_keys[] = {{{keys}}};",
        f"static const char *const tt_mime_{name}_values[] = {{{values}}};",
    ]


def mime_function() -> str:
    mimetypes.init()
    types = sorted((k, v) for k, v in mimetypes.types_map.items() if k.isascii() and v.isascii())
    suffixes = sorted(mimetypes.suffix_map.items())
    encodings = sorted(mimetypes.encodings_map.items())
    parts = [*table("type", "TT_MIME_TYPES", types), *table("suffix", "TT_MIME_SUFFIXES", suffixes)]
    return "\n".join([*parts, *table("encoding", "TT_MIME_ENCODINGS", encodings), LOOKUP])
