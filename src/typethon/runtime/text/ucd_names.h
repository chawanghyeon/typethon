static int64_t tt_ucd_name_size(int64_t i) { return (int64_t)tt_ucd_name_starts[i + 1] - tt_ucd_name_starts[i]; }

static tt_str tt_ucd_numbered_name(int64_t c) {
    int64_t n = TT_LEN(tt_ucd_numbered) / 4, i = tt_lower_bound(tt_ucd_numbered + 1, n, 4, (uint32_t)c);
    if (i == n || tt_ucd_numbered[4 * i] > (uint32_t)c) return tt_no_str();
    char text[96];
    int length = (int)tt_ucd_numbered[4 * i + 3];
    int made = snprintf(text, sizeof text, "%.*s%X", length, tt_ucd_prefixes + tt_ucd_numbered[4 * i + 2], (unsigned)c);
    return tt_str_known(text, made, made);
}

static tt_str tt_ucd_name(int64_t c, int line) {
    (void)line;
    int64_t i = tt_lower_bound(tt_ucd_name_keys, TT_LEN(tt_ucd_name_keys), 1, (uint32_t)c);
    if (i == TT_LEN(tt_ucd_name_keys) || tt_ucd_name_keys[i] != (uint32_t)c) return tt_ucd_numbered_name(c);
    int64_t n = tt_ucd_name_size(i);
    return tt_str_known(tt_ucd_name_text + tt_ucd_name_starts[i], n, n);
}

static int tt_ucd_name_order(tt_str *name, uint32_t i) {
    int64_t n = tt_ucd_name_size(i);
    int found = memcmp(name->ptr, tt_ucd_name_text + tt_ucd_name_starts[i], (size_t)(n < name->len ? n : name->len));
    return found ? found : (name->len > n) - (name->len < n);
}

static int64_t tt_ucd_lookup(tt_str *name, int line) {
    (void)line;
    int64_t from = 0, to = TT_LEN(tt_ucd_name_sorted);
    while (from < to) {
        int64_t mid = (from + to) / 2;
        int order = tt_ucd_name_order(name, tt_ucd_name_sorted[mid]);
        if (order == 0) return tt_ucd_name_keys[tt_ucd_name_sorted[mid]];
        if (order > 0) from = mid + 1;
        else to = mid;
    }
    return -1;
}
