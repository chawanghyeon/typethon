#include <zlib.h>

static tt_bytes tt_gzip_compress(tt_bytes *data, int64_t level, bool partial, int line) {
    (void)line;
    z_stream z;
    memset(&z, 0, sizeof z);
    if (data->len > (int64_t)UINT32_MAX || deflateInit2(&z, (int)level, Z_DEFLATED, 31, 8, Z_DEFAULT_STRATEGY) != Z_OK)
        tt_out_of_memory();
    int64_t cap = tt_size((int64_t)deflateBound(&z, (uLong)data->len), 1, 64);
    tt_bytes r = tt_str_alloc(cap, cap);
    z.next_in = (Bytef *)data->ptr;
    z.avail_in = (uInt)data->len;
    z.next_out = (Bytef *)r.ptr;
    z.avail_out = (uInt)cap;
    int step = deflate(&z, Z_NO_FLUSH);
    bool ok = step == Z_OK || step == Z_BUF_ERROR;
    if (ok && partial) ok = deflate(&z, Z_SYNC_FLUSH) == Z_OK;
    if (!ok || deflate(&z, Z_FINISH) != Z_STREAM_END) tt_out_of_memory();
    r.len = r.chars = cap - (int64_t)z.avail_out;
    deflateEnd(&z);
    return r;
}
