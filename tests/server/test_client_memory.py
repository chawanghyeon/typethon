import zlib
from pathlib import Path

from support.native import harness_c, run_c

from typethon.codegen.headers import header

LIMIT = 1 << 20
DATA_ERROR, MEM_ERROR = -3, -4
LIMITED = f"""static void *limited(void *old, size_t n) {{ return n > {LIMIT} ? NULL : realloc(old, n); }}
#define realloc limited
"""
MAIN = """
static void inflated(const char *coding, const unsigned char *body, int64_t size) {
    char why[200] = "";
    tt_net_buf raw = {NULL, 0, 0};
    tt_net_put(&raw, (const char *)body, size);
    int rc = tt_net_decode(coding, (int64_t)strlen(coding), &raw, why, sizeof why);
    printf("%s %d %lld %s\\n", coding, rc, (long long)raw.len, why);
    tt_net_clear(&raw);
}

static void unframed(void) {
    static char part[1 << 16];
    tt_net_buf in = {NULL, 0, 0}, out = {NULL, 0, 0};
    tt_net_frame f = {TT_NB_CLOSE, TT_NC_SIZE, 0};
    int64_t pos = 0, parts = 0;
    int rc = 0;
    tt_net_put(&in, part, sizeof part);
    for (; rc == 0; pos = 0, parts++) rc = tt_net_unframe(&f, &in, &pos, &out);
    printf("%d %d\\n", rc == TT_NB_FULL, parts > 1);
    tt_net_clear(&in);
    tt_net_clear(&out);
}

int main(void) {
    char top;
    tt_runtime_init(&top);
    inflated("deflate", small, sizeof small);
    inflated("deflate", bomb, sizeof bomb);
    inflated("deflate", bare, sizeof bare);
    inflated("deflate", cut, sizeof cut);
    inflated("gzip", small, sizeof small);
    unframed();
    fflush(stdout);
    tt_check_allocs();
    return 0;
}
"""


def failed(code: int, detail: str) -> str:
    return f"Error {code} while decompressing data: {detail}"


def raw_deflate(data: bytes) -> bytes:
    packer = zlib.compressobj(wbits=-15)
    return packer.compress(data) + packer.flush()


def array(name: str, data: bytes) -> str:
    return f"static const unsigned char {name}[] = {{{', '.join(map(str, data))}}};"


def test_a_body_too_large_for_memory_is_an_error_and_not_an_exit(tmp_path: Path) -> None:
    fits, too_large = bytes(LIMIT // 4), bytes(LIMIT * 4)
    bodies = {"small": zlib.compress(fits), "bomb": zlib.compress(too_large), "bare": raw_deflate(fits)}
    arrays = [array(name, data) for name, data in {**bodies, "cut": bodies["small"][:-6]}.items()]
    code = harness_c([LIMITED, header("client/http_decode.h"), *arrays, MAIN], {"repr"})
    small, bomb, bare, cut, gzip, unframed = run_c(code, tmp_path / "memory").splitlines()
    assert small.rstrip() == f"deflate 0 {len(fits)}"
    assert bomb == f"deflate {MEM_ERROR} {len(bodies['bomb'])} {failed(MEM_ERROR, 'out of memory')}"
    assert bare.startswith(f"deflate 0 {len(fits)}")
    assert cut.split()[:2] != ["deflate", "0"]
    assert gzip == f"gzip {DATA_ERROR} {len(bodies['small'])} {failed(DATA_ERROR, 'incorrect header check')}"
    assert unframed == "1 1"
