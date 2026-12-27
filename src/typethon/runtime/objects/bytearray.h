static bool tt_bytearray_byte(int64_t v, int line) {
    if (!tt_fits_byte(v)) tt_raise(TT_VALUE_ERROR, "byte must be in range(0, 256)", line);
    return tt_fits_byte(v);
}

static bool tt_bytearray_room(tt_bytes *b, int64_t n) {
    bool full = tt_str_static(b) || (uint64_t)n > tt_usable(b->ptr);
    return !full || tt_str_reserve(b, tt_grown(0, n, 16));
}

static bool tt_bytearray_own(tt_bytes *b) { return !tt_str_static(b) || tt_bytearray_room(b, b->len); }

static int64_t tt_bytearray_item(tt_bytes *b, int64_t i, int line) {
    return tt_check_index(&i, b->len, "bytearray index out of range", line) ? tt_byte_at(b, i) : 0;
}

static void tt_bytearray_store(tt_bytes *b, int64_t i, int64_t v, int line) {
    if (!tt_check_index(&i, b->len, "bytearray index out of range", line) || !tt_bytearray_byte(v, line)) return;
    if (tt_bytearray_own(b)) b->ptr[i] = (char)v;
}

static void tt_bytearray_push(tt_bytes *b, int64_t v, int line) {
    if (!tt_bytearray_byte(v, line) || !tt_bytearray_room(b, tt_size(b->len, 1, 1))) return;
    b->ptr[b->len] = (char)v;
    b->chars = ++b->len;
}

static void tt_bytearray_splice(tt_bytes *b, int64_t from, int64_t to, tt_bytes *part, int line) {
    int64_t tail = b->len - to, n = tt_size(from + tail, 1, part->len);
    if (!tt_bytearray_room(b, n > b->len ? n : b->len)) return;
    memmove(b->ptr + from + part->len, b->ptr + to, (size_t)tail);
    tt_put(b->ptr, from, part->ptr, part->len);
    b->len = b->chars = n;
}

static void tt_bytearray_reverse(tt_bytes *b, int line) {
    if (b->len < 2 || !tt_bytearray_own(b)) return;
    for (int64_t i = 0, j = b->len - 1; i < j; i++, j--) {
        char c = b->ptr[i];
        b->ptr[i] = b->ptr[j];
        b->ptr[j] = c;
    }
}
