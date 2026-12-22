static int64_t tt_jwt_utc_seconds(tt_N_datetime a, int line) {
    (void)line;
    return tt_floordiv(tt_dt_utc_key(&a) - TT_DT_EPOCH_US, TT_DT_US_SEC);
}
