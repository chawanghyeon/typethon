#include <zlib.h>

#define TT_ZLIB_PIECE ((int64_t)UINT32_MAX)

static uInt tt_zlib_piece(int64_t *left) {
    int64_t piece = *left < TT_ZLIB_PIECE ? *left : TT_ZLIB_PIECE;
    *left -= piece;
    return (uInt)piece;
}

static int tt_zlib_step(z_stream *z, int64_t *in, int64_t *out, int flush) {
    int step;
    do {
        if (z->avail_in == 0) z->avail_in = tt_zlib_piece(in);
        if (z->avail_out == 0) z->avail_out = tt_zlib_piece(out);
        step = deflate(z, *in ? Z_NO_FLUSH : flush);
    } while (step == Z_OK && (*in || (z->avail_out == 0 && *out) || (flush == Z_FINISH && *out)));
    return step;
}

typedef enum { TT_DEFLATE_WHOLE, TT_DEFLATE_FLUSHED, TT_DEFLATE_PARTIAL } tt_deflate_steps;

static tt_bytes tt_deflated(tt_bytes *data, int level, int wbits, tt_deflate_steps steps) {
    z_stream z;
    memset(&z, 0, sizeof z);
    if (deflateInit2(&z, level, Z_DEFLATED, wbits, 8, Z_DEFAULT_STRATEGY) != Z_OK) tt_out_of_memory();
    int64_t in = data->len, cap = tt_size((int64_t)deflateBound(&z, (uLong)in), in / TT_ZLIB_PIECE + 1, 64), out = cap;
    tt_bytes r = tt_str_alloc(cap, cap);
    z.next_in = (Bytef *)data->ptr;
    z.next_out = (Bytef *)r.ptr;
    int step = steps == TT_DEFLATE_WHOLE ? Z_OK : tt_zlib_step(&z, &in, &out, Z_NO_FLUSH);
    bool ok = step == Z_OK || step == Z_BUF_ERROR;
    if (ok && steps == TT_DEFLATE_PARTIAL) ok = tt_zlib_step(&z, &in, &out, Z_SYNC_FLUSH) == Z_OK;
    if (!ok || tt_zlib_step(&z, &in, &out, Z_FINISH) != Z_STREAM_END) tt_out_of_memory();
    r.len = r.chars = cap - out - (int64_t)z.avail_out;
    deflateEnd(&z);
    return r;
}

static tt_bytes tt_gzip_compress(tt_bytes *data, int level, bool partial, int line) {
    (void)line;
    return tt_deflated(data, level, 31, partial ? TT_DEFLATE_PARTIAL : TT_DEFLATE_FLUSHED);
}

static TT_THREAD int64_t tt_zlib_status;
static TT_THREAD int64_t tt_zlib_used;
static TT_THREAD char tt_zlib_message[96];

static tt_bytes tt_fs_zlib_deflate(tt_bytes *data, int level, int wbits, int line) {
    (void)line;
    return tt_deflated(data, level, wbits, TT_DEFLATE_WHOLE);
}

static const char *tt_zlib_text(z_stream *z, int step) {
    if (z->msg) return z->msg;
    if (step == Z_BUF_ERROR) return "incomplete or truncated stream";
    if (step == Z_STREAM_ERROR) return "inconsistent stream state";
    return step == Z_DATA_ERROR ? "invalid input data" : "";
}

static tt_bytes tt_fs_zlib_inflate(tt_bytes *data, int64_t start, int wbits, int64_t most, int line) {
    (void)line;
    z_stream z;
    memset(&z, 0, sizeof z);
    tt_zlib_status = 0;
    tt_zlib_used = 0;
    tt_zlib_message[0] = 0;
    if (inflateInit2(&z, wbits) != Z_OK) tt_out_of_memory();
    tt_text out = {0};
    char chunk[16384];
    z.next_in = (Bytef *)data->ptr + start;
    int64_t in = data->len - start, left = most < 0 ? INT64_MAX : most;
    int step = Z_OK;
    while (step == Z_OK && left > 0) {
        if (z.avail_in == 0) z.avail_in = tt_zlib_piece(&in);
        uInt room = left < (int64_t)sizeof chunk ? (uInt)left : (uInt)sizeof chunk;
        z.next_out = (Bytef *)chunk;
        z.avail_out = room;
        step = inflate(&z, Z_NO_FLUSH);
        tt_text_put(&out, chunk, room - z.avail_out);
        left -= room - z.avail_out;
    }
    tt_zlib_used = data->len - start - in - (int64_t)z.avail_in;
    if (step != Z_STREAM_END && step != Z_OK) {
        tt_zlib_status = step;
        snprintf(tt_zlib_message, sizeof tt_zlib_message, "%s", tt_zlib_text(&z, step));
    }
    inflateEnd(&z);
    tt_bytes r = tt_str_known(out.ptr, (int64_t)out.len, (int64_t)out.len);
    tt_free(out.ptr);
    return r;
}

static int64_t tt_fs_zlib_status(int line) {
    (void)line;
    return tt_zlib_status;
}

static int64_t tt_fs_zlib_used(int line) {
    (void)line;
    return tt_zlib_used;
}

static tt_str tt_fs_zlib_message(int line) {
    (void)line;
    return tt_outside_said(tt_zlib_message);
}

static int64_t tt_checksum(uLong (*sum)(uLong, const Bytef *, uInt), tt_bytes *data, uint32_t value) {
    uLong total = value;
    for (int64_t at = 0; at < data->len; at += INT32_MAX) {
        int64_t left = data->len - at;
        total = sum(total, (const Bytef *)data->ptr + at, (uInt)(left < INT32_MAX ? left : INT32_MAX));
    }
    return (int64_t)total;
}

static int64_t tt_fs_zlib_crc32(tt_bytes *data, uint32_t value, int line) {
    (void)line;
    return tt_checksum(crc32, data, value);
}

static int64_t tt_fs_zlib_adler32(tt_bytes *data, uint32_t value, int line) {
    (void)line;
    return tt_checksum(adler32, data, value);
}
