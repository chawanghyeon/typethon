import re

from typethon.middle.types import BOOL, BYTES, FLOAT, INT, NONE, STR, Type

HIDDEN = "ttfs__"
FS_PREFIX = "tt_fs_"
PATH = "path"
PATH_NAME = re.compile(r"_pathlib_Path_*")
QUALIFIER = "__"
PATH_HIDDEN = ("divide", "make")
PATH_PROPERTIES = (
    "name",
    "stem",
    "suffix",
    "suffixes",
    "parent",
    "parents",
    "parts",
    "anchor",
    "drive",
    "root",
)
FS_CALLS: dict[str, tuple[tuple[Type, ...], Type | str]] = {
    "raw": ((STR,), PATH),
    "kind": ((STR, BOOL), INT),
    "stat": ((STR, BOOL), NONE),
    "stat_part": ((INT,), INT),
    "size": ((STR,), INT),
    "same": ((STR, STR), BOOL),
    "samefile": ((STR, STR), BOOL),
    "executable": ((STR,), BOOL),
    "getcwd": ((), STR),
    "env": ((STR,), STR),
    "expanduser": ((STR,), STR),
    "readlink": ((STR,), STR),
    "mkdir": ((STR, INT), NONE),
    "rmdir": ((STR,), NONE),
    "unlink": ((STR,), NONE),
    "chmod": ((STR, INT), NONE),
    "rename": ((STR, STR), NONE),
    "symlink": ((STR, STR), NONE),
    "touch": ((STR, BOOL, INT), NONE),
    "scan": ((STR,), INT),
    "scan_name": ((INT,), STR),
    "scan_free": ((), NONE),
    "read_bytes": ((STR,), BYTES),
    "write_bytes": ((STR, BYTES), INT),
    "copyfile": ((STR, STR), NONE),
    "copystat": ((STR, STR), NONE),
    "copymode": ((STR, STR), NONE),
    "copytree": ((STR, STR, BOOL), NONE),
    "rmtree": ((STR, BOOL), NONE),
    "random_name": ((INT,), STR),
    "float_bits": ((FLOAT, INT), INT),
    "bits_float": ((INT, INT), FLOAT),
    "uname": ((INT,), STR),
    "username": ((), STR),
    "zlib_deflate": ((BYTES, INT, INT), BYTES),
    "zlib_inflate": ((BYTES, INT), BYTES),
    "zlib_status": ((), INT),
    "clock": ((), INT),
    "zlib_used": ((), INT),
    "zlib_message": ((), STR),
    "zlib_crc32": ((BYTES, INT), INT),
    "zlib_adler32": ((BYTES, INT), INT),
    "redirect_begin": ((), NONE),
    "redirect_end": ((), STR),
    "proc_run": ((STR, STR, STR, BYTES, INT, FLOAT), INT),
    "proc_state": ((), INT),
    "proc_out": ((), BYTES),
    "proc_err": ((), BYTES),
}


def is_path_name(name: str) -> bool:
    return PATH_NAME.fullmatch(name) is not None


def c_name(name: str) -> str:
    return f"{FS_PREFIX}{name}"
