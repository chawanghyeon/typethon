from typethon.libraries.entries import SYSTEM
from typethon.middle.library import ErrorNumber, Header, Library, internal_name
from typethon.middle.limits import AS_GROUP, AS_INT, AS_SIGNED, AS_SYSTEM, AS_USER, AS_WORD, Waits
from typethon.middle.natives import Natives, Signatures, native_table
from typethon.middle.types import BOOL, BYTES, FILE, FLOAT, INT, NEVER, NONE, STR, Prim

FILES = "system/fs.h"
PROCESS, SOCKETS = "system/process.h", "system/sockets.h"
GZIP = "system/gzip.h"
FILE_CALLS: Signatures = {
    "fs_kind": ((AS_SYSTEM, BOOL), INT),
    "fs_stat": ((AS_SYSTEM, BOOL), NONE),
    "fs_stat_part": ((INT,), INT),
    "fs_size": ((AS_SYSTEM,), INT),
    "fs_same": ((AS_SYSTEM, AS_SYSTEM), BOOL),
    "fs_samefile": ((AS_SYSTEM, AS_SYSTEM), BOOL),
    "fs_getcwd": ((), STR),
    "fs_env": ((AS_SYSTEM,), STR),
    "fs_warn": ((STR,), NONE),
    "fs_setenv": ((AS_SYSTEM, AS_SYSTEM), NONE),
    "fs_unsetenv": ((AS_SYSTEM,), NONE),
    "fs_env_count": ((), INT),
    "fs_env_entry": ((INT,), STR),
    "fs_expanduser": ((STR,), Waits(STR)),
    "fs_readlink": ((AS_SYSTEM,), STR),
    "fs_mkdir": ((AS_SYSTEM, AS_INT), NONE),
    "fs_rmdir": ((AS_SYSTEM,), NONE),
    "fs_unlink": ((AS_SYSTEM,), NONE),
    "fs_chmod": ((AS_SYSTEM, AS_INT), NONE),
    "fs_lchmod": ((AS_SYSTEM, AS_INT), NONE),
    "fs_chown": ((AS_SYSTEM, AS_USER, AS_GROUP), NONE),
    "fs_account": ((AS_WORD, BOOL), Waits(STR)),
    "fs_account_id": ((AS_SYSTEM, BOOL), Waits(INT)),
    "fs_space": ((AS_SYSTEM,), NONE),
    "fs_terminal": ((AS_INT,), INT),
    "fs_access": ((AS_SYSTEM, AS_INT), BOOL),
    "fs_rename": ((AS_SYSTEM, AS_SYSTEM), NONE),
    "fs_replace": ((AS_SYSTEM, AS_SYSTEM), NONE),
    "fs_symlink": ((AS_SYSTEM, AS_SYSTEM), NONE),
    "fs_link": ((AS_SYSTEM, AS_SYSTEM), NONE),
    "fs_touch": ((AS_SYSTEM, BOOL, AS_INT), Waits(NONE)),
    "fs_scan": ((AS_SYSTEM,), Waits(INT)),
    "fs_scan_name": ((INT,), STR),
    "fs_scan_kind": ((INT,), INT),
    "fs_scan_free": ((), NONE),
    "fs_read_bytes": ((AS_SYSTEM,), Waits(BYTES)),
    "fs_write_bytes": ((AS_SYSTEM, BYTES), Waits(INT)),
    "fs_copyfile": ((AS_SYSTEM, AS_SYSTEM), Waits(NONE)),
    "fs_copystat": ((AS_SYSTEM, AS_SYSTEM, BOOL, BOOL), NONE),
    "fs_rmtree": ((AS_SYSTEM, BOOL, BOOL, BOOL, BOOL), Waits(NONE)),
    "fs_random_name": ((INT,), STR),
    "fs_fd_create": ((AS_SYSTEM,), Waits(INT)),
    "fs_fd_read": ((AS_INT, INT, INT), Waits(BYTES)),
    "fs_fd_write": ((AS_INT, BYTES, INT), Waits(NONE)),
    "fs_fd_size": ((AS_INT,), INT),
    "fs_fd_truncate": ((AS_INT, INT), NONE),
    "fs_fd_close": ((AS_INT,), NONE),
    "fs_float_bits": ((FLOAT, INT, BOOL), INT),
    "fs_bits_float": ((INT, INT), FLOAT),
    "fs_uname": ((INT,), STR),
    "fs_username": ((), Waits(STR)),
    "fs_libc": ((), STR),
    "fs_tty_open": ((), Waits(INT)),
    "fs_tty_hush": ((AS_INT,), Waits(BOOL)),
    "fs_tty_say": ((AS_INT, STR), Waits(NONE)),
    "fs_tty_line": ((AS_INT,), Waits(STR)),
    "fs_tty_restore": ((AS_INT,), Waits(NONE)),
    "fs_clock": ((), INT),
    "fs_local_part": ((INT, INT), INT),
}
PRINTED = Prim("printed")
SINK_CALLS: Signatures = {
    "sink_none": ((), PRINTED),
    "sink_enter": ((PRINTED,), Waits(PRINTED)),
    "sink_file": ((FILE,), Waits(PRINTED)),
    "sink_leave": ((PRINTED,), Waits(NONE)),
    "sink_seen": ((PRINTED,), Waits(STR)),
    "sink_taken": ((PRINTED,), Waits(STR)),
    "sink_shut": ((PRINTED,), NONE),
}
ZLIB_CALLS: Signatures = {
    "fs_zlib_deflate": ((BYTES, AS_INT, AS_INT), BYTES),
    "fs_zlib_inflate": ((BYTES, INT, AS_INT, INT), BYTES),
    "fs_zlib_status": ((), INT),
    "fs_zlib_used": ((), INT),
    "fs_zlib_message": ((), STR),
    "fs_zlib_crc32": ((BYTES, AS_WORD), INT),
    "fs_zlib_adler32": ((BYTES, AS_WORD), INT),
}
PROCESS_CALLS: Signatures = {
    "fs_proc_run": ((STR, STR, STR, BYTES, INT, FLOAT, AS_INT, AS_INT, AS_INT), Waits(INT)),
    "fs_proc_start": ((STR, STR, STR, INT, AS_INT, AS_INT, AS_INT), Waits(INT)),
    "fs_proc_end": ((AS_INT,), INT),
    "fs_proc_undo": ((AS_INT,), Waits(NONE)),
    "fs_proc_leave": ((AS_INT,), Waits(NONE)),
    "fs_proc_talk": ((AS_INT, AS_INT, AS_INT, BYTES, FLOAT), Waits(INT)),
    "fs_proc_reap": ((AS_INT, FLOAT), Waits(INT)),
    "fs_proc_signal": ((AS_INT, AS_INT), NONE),
    "fs_proc_replace": ((AS_SYSTEM, STR, STR, INT), NEVER),
    "fs_proc_state": ((), INT),
    "fs_proc_out": ((), BYTES),
    "fs_proc_err": ((), BYTES),
}
SOCKET_CALLS: Signatures = {
    "fs_sock_resolve": ((AS_SYSTEM,), Waits(STR)),
    "fs_sock_failure": ((), NONE),
    "fs_sock_unknown": ((), BOOL),
    "fs_sock_host": ((AS_SYSTEM, BOOL), Waits(STR)),
    "fs_sock_limit": ((FLOAT,), NONE),
    "fs_sock_timeout": ((), FLOAT),
    "fs_sock_patience": ((FLOAT,), FLOAT),
    "fs_sock_aton": ((AS_SYSTEM,), BYTES),
    "fs_sock_pton": ((AS_SIGNED, AS_SYSTEM), BYTES),
    "fs_sock_ntop": ((AS_SIGNED, BYTES), STR),
}
LOOKUP_ERRORS = {
    "TT_GAI_ERROR": internal_name("socket", "gaierror"),
    "TT_HOST_ERROR": internal_name("socket", "herror"),
}


def lookup_errors(number: ErrorNumber) -> list[str]:
    known = {macro: number(name) for macro, name in LOOKUP_ERRORS.items()}
    return [f"#define {macro} {code}" for macro, code in known.items() if code.startswith("(")]


NATIVES: Natives = {
    **native_table({"fs_refuse": ((AS_INT, STR), NEVER)}),
    **native_table(SINK_CALLS),
    **native_table(FILE_CALLS, (FILES,)),
    **native_table(ZLIB_CALLS, (GZIP,)),
    **native_table(PROCESS_CALLS, (PROCESS,)),
    **native_table(SOCKET_CALLS, (SOCKETS,)),
}
HEADERS = (
    Header(SYSTEM),
    Header(FILES),
    Header(PROCESS, needs=(FILES,)),
    Header(SOCKETS, before=lookup_errors),
    Header(GZIP, link=("-lz",)),
)
LIBRARY = Library(name="filesystem", natives=NATIVES, headers=HEADERS)
