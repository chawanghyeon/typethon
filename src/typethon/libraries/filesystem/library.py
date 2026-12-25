from typethon.libraries.entries import SYSTEM
from typethon.middle.library import Header, Library
from typethon.middle.natives import Natives, Signatures, native_table
from typethon.middle.types import BOOL, BYTES, FLOAT, INT, NONE, STR

FILES = "system/fs.h"
PROCESS, SOCKETS = "system/process.h", "system/sockets.h"
GZIP = "system/gzip.h"
FILE_CALLS: Signatures = {
    "fs_kind": ((STR, BOOL), INT),
    "fs_stat": ((STR, BOOL), NONE),
    "fs_stat_part": ((INT,), INT),
    "fs_size": ((STR,), INT),
    "fs_same": ((STR, STR), BOOL),
    "fs_samefile": ((STR, STR), BOOL),
    "fs_executable": ((STR,), BOOL),
    "fs_getcwd": ((), STR),
    "fs_env": ((STR,), STR),
    "fs_warn": ((STR,), NONE),
    "fs_setenv": ((STR, STR), NONE),
    "fs_unsetenv": ((STR,), NONE),
    "fs_env_count": ((), INT),
    "fs_env_entry": ((INT,), STR),
    "fs_expanduser": ((STR,), STR),
    "fs_readlink": ((STR,), STR),
    "fs_mkdir": ((STR, INT), NONE),
    "fs_rmdir": ((STR,), NONE),
    "fs_unlink": ((STR,), NONE),
    "fs_chmod": ((STR, INT), NONE),
    "fs_rename": ((STR, STR), NONE),
    "fs_symlink": ((STR, STR), NONE),
    "fs_touch": ((STR, BOOL, INT), NONE),
    "fs_scan": ((STR,), INT),
    "fs_scan_name": ((INT,), STR),
    "fs_scan_free": ((), NONE),
    "fs_read_bytes": ((STR,), BYTES),
    "fs_write_bytes": ((STR, BYTES), INT),
    "fs_copyfile": ((STR, STR), NONE),
    "fs_copystat": ((STR, STR), NONE),
    "fs_copymode": ((STR, STR), NONE),
    "fs_copytree": ((STR, STR, BOOL), NONE),
    "fs_rmtree": ((STR, BOOL), NONE),
    "fs_random_name": ((INT,), STR),
    "fs_fd_create": ((STR,), INT),
    "fs_fd_read": ((INT, INT, INT), BYTES),
    "fs_fd_write": ((INT, BYTES, INT), NONE),
    "fs_fd_size": ((INT,), INT),
    "fs_fd_truncate": ((INT, INT), NONE),
    "fs_fd_close": ((INT,), NONE),
    "fs_float_bits": ((FLOAT, INT), INT),
    "fs_bits_float": ((INT, INT), FLOAT),
    "fs_uname": ((INT,), STR),
    "fs_username": ((), STR),
    "fs_clock": ((), INT),
    "fs_local_part": ((INT, INT), INT),
    "fs_redirect_begin": ((), NONE),
    "fs_redirect_end": ((), STR),
}
ZLIB_CALLS: Signatures = {
    "fs_zlib_deflate": ((BYTES, INT, INT), BYTES),
    "fs_zlib_inflate": ((BYTES, INT), BYTES),
    "fs_zlib_status": ((), INT),
    "fs_zlib_used": ((), INT),
    "fs_zlib_message": ((), STR),
    "fs_zlib_crc32": ((BYTES, INT), INT),
    "fs_zlib_adler32": ((BYTES, INT), INT),
}
PROCESS_CALLS: Signatures = {
    "fs_proc_run": ((STR, STR, STR, BYTES, INT, FLOAT), INT),
    "fs_proc_streams": ((INT, INT, INT), NONE),
    "fs_proc_start": ((STR, STR, STR, INT), INT),
    "fs_proc_end": ((INT,), INT),
    "fs_proc_apart": ((INT,), INT),
    "fs_proc_talk": ((INT, INT, INT, BYTES, FLOAT), INT),
    "fs_proc_reap": ((INT, FLOAT), INT),
    "fs_proc_signal": ((INT, INT), NONE),
    "fs_proc_state": ((), INT),
    "fs_proc_out": ((), BYTES),
    "fs_proc_err": ((), BYTES),
}
NATIVES: Natives = {
    **native_table(FILE_CALLS, (FILES,)),
    **native_table(ZLIB_CALLS, (GZIP,)),
    **native_table(PROCESS_CALLS, (PROCESS,)),
}
HEADERS = (Header(SYSTEM), Header(FILES), Header(PROCESS, needs=(FILES,)), Header(SOCKETS), Header(GZIP, link=("-lz",)))
LIBRARY = Library(name="filesystem", natives=NATIVES, headers=HEADERS)
