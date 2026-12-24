static int64_t tt_ucd_number(int64_t c) {
    int64_t i = tt_lower_bound(tt_ucd_number_keys, TT_LEN(tt_ucd_number_keys), 1, (uint32_t)c);
    return i < TT_LEN(tt_ucd_number_keys) && tt_ucd_number_keys[i] == (uint32_t)c ? i : -1;
}

static int64_t tt_ucd_decimal(int64_t c, int line) {
    (void)line;
    int64_t i = tt_ucd_number(c);
    return i < 0 ? -1 : (int64_t)tt_ucd_decimals[i] - 1;
}

static int64_t tt_ucd_digit(int64_t c, int line) {
    (void)line;
    int64_t i = tt_ucd_number(c);
    return i < 0 ? -1 : (int64_t)tt_ucd_digits[i] - 1;
}

static double tt_ucd_numeric(int64_t c, int line) {
    (void)line;
    int64_t i = tt_ucd_number(c);
    return i < 0 ? NAN : tt_ucd_numerics[i];
}
