from pathlib import Path

from support.native import GUARD, program_c, run_c, run_cpython

from typethon.codegen.headers import CProgram

PIECE = "#define TT_ZLIB_PIECE ((int64_t)UINT32_MAX)"
PROGRAM = f"""import gzip
import random
import zlib


def main() -> None:
    noise = random.randbytes(20_011)
    for data in (b"", b"a", b"typethon " * 4_000, noise):
        for level in (0, 1, 6, 9):
            packed = zlib.compress(data, level)
            print(len(data), level, zlib.decompress(packed) == data)
        print(gzip.decompress(gzip.compress(data, mtime=0)) == data)
        try:
            zlib.decompress(zlib.compress(data)[:-1])
        except zlib.error as e:
            print(e)
{GUARD}"""


def test_data_longer_than_one_step_of_zlib_is_packed_and_read_in_pieces(tmp_path: Path) -> None:
    code = program_c(PROGRAM)
    assert PIECE in code.text
    for size in (1, 7, 1000, 16384):
        small = CProgram(code.text.replace(PIECE, f"#define TT_ZLIB_PIECE ((int64_t){size})"), code.link)
        assert run_c(small, tmp_path / f"pieces{size}") == run_cpython(PROGRAM).stdout
