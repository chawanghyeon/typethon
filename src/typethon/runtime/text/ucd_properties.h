static uint32_t tt_ucd_kind(int64_t c) {
    return tt_ucd_kinds[tt_lower_bound(tt_ucd_starts, TT_LEN(tt_ucd_starts), 1, (uint32_t)c + 1) - 1];
}

static tt_str tt_ucd_code(uint32_t letters) {
    char text[4];
    int64_t n = 0;
    for (int shift = 24; shift >= 0; shift -= 8)
        if (letters >> shift & 0xFF) text[n++] = (char)(letters >> shift & 0xFF);
    return tt_str_known(text, n, n);
}

static tt_str tt_ucd_category(int64_t c, int line) {
    (void)line;
    return tt_ucd_code(tt_ucd_categories[tt_ucd_kind(c)]);
}

static tt_str tt_ucd_bidirectional(int64_t c, int line) {
    (void)line;
    return tt_ucd_code(tt_ucd_directions[tt_ucd_kind(c)]);
}

static tt_str tt_ucd_width(int64_t c, int line) {
    (void)line;
    return tt_ucd_code(tt_ucd_widths[tt_ucd_kind(c)]);
}

static int64_t tt_ucd_combining(int64_t c, int line) {
    (void)line;
    return c < 0x300 ? 0 : tt_ucd_classes[tt_ucd_kind(c)];
}

static int64_t tt_ucd_mirrored(int64_t c, int line) {
    (void)line;
    return tt_ucd_mirrors[tt_ucd_kind(c)];
}
