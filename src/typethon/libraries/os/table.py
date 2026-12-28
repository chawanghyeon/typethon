import os
from dataclasses import replace

from typethon.codegen.c_names import ctype, mangle
from typethon.libraries.entries import Entry, Maybe, arg, entry, passed, waiting
from typethon.libraries.filesystem.library import FILES, PROCESS
from typethon.middle.library import ConstantValue
from typethon.middle.limits import C_INT, GROUP, SIGNED, USER
from typethon.middle.types import BOOL, BYTES, FLOAT, INT, NEVER, NONE, STR, ListT, OptT, TupleT

KEY = passed("key")
GETENV = "tt_os_getenv({0}, {line})"
GETENV_OR = "tt_os_getenv_or({0}, {1}, {line})"
PATH = passed("path")
FILENAME = passed("filename")
SRC = passed("src")
DST = passed("dst")
FD = arg("fd", INT, limit=C_INT)
MODE = arg("mode", INT, limit=C_INT)
NEW_MODE = arg("mode", INT, default="511", limit=C_INT)
SIGNAL, STATUS = arg("signal", INT, limit=C_INT), arg("status", INT, limit=C_INT)
GROUP_ID, GROUP_SIGNAL = arg("pgid", INT, limit=SIGNED), arg("signal", INT, limit=SIGNED)
UID, GID = arg("uid", INT, limit=USER), arg("gid", INT, limit=GROUP)
TIMES = OptT(TupleT((FLOAT, FLOAT)))


def with_files(made: Entry) -> Entry:
    return replace(made, includes=(FILES,))


def with_process(made: Entry) -> Entry:
    return replace(made, includes=(PROCESS,))


def getenv() -> str:
    optional = ctype(OptT(STR))
    return (
        f"static {optional} tt_os_getenv(tt_str *k, int line) {{\n"
        "    const char *v = tt_env_lookup(k);\n"
        f"    return v ? tt_some_{mangle(OptT(STR))}(tt_outside_cstr(v, line)) : ({optional}){{0}};\n}}"
    )


def getenv_maybe() -> str:
    held = mangle(OptT(STR))
    return (
        f"static tt_{held} tt_os_getenv_maybe(tt_str *k, tt_{held} *other, int line) {{\n"
        "    const char *v = tt_env_lookup(k);\n"
        f"    return v ? tt_some_{held}(tt_outside_cstr(v, line)) : tt_copy_{held}(other);\n}}"
    )


def listdir_maybe() -> str:
    held = mangle(OptT(STR))
    return (
        f"static tt_L_str tt_os_listdir_maybe(tt_{held} *path, int line) {{\n"
        '    tt_str here = tt_str_view(".", 1);\n'
        f"    return tt_os_listdir(path->has ? tt_val_{held}(path) : &here, line);\n}}"
    )


def listdir() -> str:
    return (
        "static tt_L_str tt_os_listdir(tt_str *path, int line) {\n"
        '    int64_t n = tt_fs_scan_as(path, "listdir", line);\n'
        "    tt_L_str r = tt_new_L_str(tt_unwinding ? 0 : n);\n"
        "    for (int64_t i = 0; i < n && !tt_unwinding; i++)\n"
        "        tt_push_L_str(&r, tt_fs_scan_name(i, line));\n"
        "    tt_fs_scan_free(line);\n"
        "    return r;\n}"
    )


def splitext() -> str:
    pair = ctype(TupleT((STR, STR)))
    return (
        f"static {pair} tt_os_splitext(tt_str *p) {{\n"
        "    int64_t k = tt_path_ext_at(p);\n"
        f"    return ({pair}){{tt_str_new(p->ptr, k), tt_str_new(p->ptr + k, p->len - k)}};\n}}"
    )


def split() -> str:
    pair = ctype(TupleT((STR, STR)))
    return (
        f"static {pair} tt_os_split(tt_str *p) {{\n    return ({pair}){{tt_path_dirname(p), tt_path_basename(p)}};\n}}"
    )


def pipe() -> str:
    pair = ctype(TupleT((INT, INT)))
    return (
        f"static {pair} tt_os_pipe(int line) {{\n"
        "    int fds[2] = {-1, -1};\n"
        "    if (tt_fs_known(pipe(fds), line) == 0)\n"
        "        for (int i = 0; i < 2; i++) fcntl(fds[i], F_SETFD, FD_CLOEXEC);\n"
        f"    return ({pair}){{fds[0], fds[1]}};\n}}"
    )


def cpu_count() -> str:
    optional = ctype(OptT(INT))
    return (
        f"static {optional} tt_os_cpu_count(void) {{\n"
        "    long n = sysconf(_SC_NPROCESSORS_ONLN);\n"
        f"    return n > 0 ? tt_some_{mangle(OptT(INT))}(n) : ({optional}){{0}};\n}}"
    )


def utime() -> str:
    return (
        f"static void tt_os_utime(tt_str *path, {ctype(TIMES)} times, int line) {{\n"
        "    tt_fs_utime(path, times.has, times.has ? times.val.f0 : 0, times.has ? times.val.f1 : 0, line);\n}"
    )


OTHER = arg("default", STR, maybe=True)
GETENV_MAYBE = Maybe(OptT(STR), "tt_os_getenv_maybe({0}, {1}, {line})", getenv_maybe)
TABLE = {
    "os.getenv": replace(entry(OptT(STR), GETENV, KEY), helper=getenv),
    "os.getenv/2": replace(entry(STR, GETENV_OR, KEY, OTHER), given_none=GETENV_MAYBE),
    "os.environ.$get": replace(entry(OptT(STR), GETENV, KEY, label="`os.environ.get`"), helper=getenv),
    "os.environ.$get/2": replace(entry(STR, GETENV_OR, KEY, OTHER, label="`os.environ.get`"), given_none=GETENV_MAYBE),
    "os.environ.$item": entry(STR, "tt_os_environ_item({0}, {line})", KEY, label="`os.environ[...]`"),
    "os.environ.$has": entry(BOOL, "(tt_env_lookup({0}) != NULL)", KEY, label="`in os.environ`"),
    "os._exit": entry(NEVER, "tt_os_exit({0}, {line})", STATUS),
    "os.abort": entry(NEVER, "abort()"),
    **{
        f"os.{name}": entry(INT, f"(int64_t){name}()")
        for name in ("getpid", "getppid", "getpgrp", "getuid", "geteuid", "getgid", "getegid")
    },
    **{
        f"os.{name}": with_files(entry(INT, f"tt_fs_known({name}({{0}}), {{line}})", arg("pid", INT, limit=SIGNED)))
        for name in ("getpgid", "getsid")
    },
    "os.setsid": with_files(entry(NONE, "tt_fs_known(setsid(), {line})")),
    "os.umask": entry(INT, "(int64_t)umask({0})", arg("mask", INT, limit=C_INT)),
    "os.system": waiting(with_process(entry(INT, "tt_proc_system({0}, {line})", passed("command")))),
    "os.nice": with_process(entry(INT, "tt_proc_nice({0}, {line})", arg("increment", INT, limit=C_INT))),
    "os.waitstatus_to_exitcode": with_process(entry(INT, "tt_proc_exit_code({0}, {line})", STATUS)),
    "os.cpu_count": replace(entry(OptT(INT), "tt_os_cpu_count()"), helper=cpu_count),
    "os.urandom": entry(BYTES, "tt_random_bytes({0}, {line})", arg("size", INT)),
    "os.strerror": entry(STR, "tt_outside_said(strerror({0}))", arg("code", INT, limit=C_INT)),
    "os.open": waiting(
        with_files(entry(INT, "tt_fs_open({0}, {1}, {2}, {line})", PATH, arg("flags", INT, limit=C_INT), NEW_MODE))
    ),
    "os.read": waiting(with_files(entry(BYTES, "tt_fs_read({0}, {1}, {line})", FD, arg("length", INT)))),
    "os.write": waiting(with_files(entry(INT, "tt_fs_write({0}, {1}, {line})", FD, arg("data", BYTES)))),
    "os.close": with_files(entry(NONE, "tt_fs_known(close({0}), {line})", FD)),
    "os.dup": with_files(entry(INT, "tt_fs_known(fcntl({0}, F_DUPFD_CLOEXEC, 0), {line})", FD)),
    "os.dup2": with_files(
        entry(
            INT,
            "tt_fs_dup2({0}, {1}, {2}, {line})",
            FD,
            arg("fd2", INT, limit=C_INT),
            arg("inheritable", BOOL, default="True"),
        )
    ),
    "os.pipe": replace(entry(TupleT((INT, INT)), "tt_os_pipe({line})"), helper=pipe, includes=(FILES,)),
    "os.fsync": waiting(with_files(entry(NONE, "tt_fs_fsync({0}, {line})", FD))),
    "os.fchmod": with_files(entry(NONE, "tt_fs_known(fchmod({0}, {1}), {line})", FD, MODE)),
    "os.isatty": entry(BOOL, "(isatty({0}) == 1)", FD),
    "os.access": with_files(entry(BOOL, "tt_fs_access({0}, {1}, {line})", PATH, MODE)),
    "os.chdir": with_files(entry(NONE, "tt_fs_chdir({0}, {line})", PATH)),
    "os.truncate": with_files(entry(NONE, "tt_fs_truncate({0}, {1}, {line})", PATH, arg("length", INT))),
    "os.utime": replace(
        entry(NONE, "tt_os_utime({0}, {1}, {line})", PATH, arg("times", TIMES, default="None")),
        helper=utime,
        includes=(FILES,),
    ),
    "os.kill": entry(NONE, "tt_os_kill({0}, {1}, {line})", arg("pid", INT, limit=SIGNED), SIGNAL),
    "os.killpg": entry(NONE, "tt_os_killpg({0}, {1}, {line})", GROUP_ID, GROUP_SIGNAL),
    "os.getcwd": entry(STR, "tt_os_getcwd({line})"),
    "os.listdir": replace(
        with_files(entry(ListT(STR), "tt_os_listdir({0}, {line})", passed("path", default='"."', maybe=True))),
        helper=listdir,
        waits=True,
        given_none=Maybe(ListT(STR), "tt_os_listdir_maybe({0}, {line})", listdir_maybe),
    ),
    "os.makedirs": entry(
        NONE,
        "tt_os_makedirs({0}, {1}, {2}, {line})",
        passed("name"),
        NEW_MODE,
        arg("exist_ok", BOOL, default="False"),
    ),
    "os.mkdir": with_files(entry(NONE, "tt_fs_mkdir({0}, {1}, {line})", PATH, NEW_MODE)),
    "os.rmdir": with_files(entry(NONE, "tt_fs_rmdir({0}, {line})", PATH)),
    "os.chmod": with_files(entry(NONE, "tt_fs_chmod({0}, {1}, {line})", PATH, MODE)),
    "os.chown": with_files(entry(NONE, "tt_fs_chown({0}, {1}, {2}, {line})", PATH, UID, GID)),
    "os.remove": entry(NONE, 'tt_os_remove({0}, "remove", {line})', PATH),
    "os.unlink": entry(NONE, 'tt_os_remove({0}, "unlink", {line})', PATH),
    "os.rename": with_files(entry(NONE, "tt_fs_rename({0}, {1}, {line})", SRC, DST)),
    "os.replace": with_files(entry(NONE, "tt_fs_replace({0}, {1}, {line})", SRC, DST)),
    "os.link": with_files(entry(NONE, "tt_fs_link({0}, {1}, {line})", SRC, DST)),
    "os.symlink": with_files(
        entry(NONE, "tt_fs_symlink({0}, {1}, {line})", SRC, DST, arg("target_is_directory", BOOL, default="False"))
    ),
    "os.readlink": with_files(entry(STR, "tt_fs_readlink({0}, {line})", PATH)),
    "os.path.islink": entry(BOOL, "tt_path_stat({0}, S_IFLNK)", PATH),
    "os.path.join/1": entry(STR, "tt_copy_str({0})", arg("a", STR)),
    "os.path.join/2": entry(STR, "tt_path_join({0}, {1})", arg("a", STR), arg("p", STR)),
    "os.path.exists": entry(BOOL, "tt_path_stat({0}, 0)", PATH),
    "os.path.isfile": entry(BOOL, "tt_path_stat({0}, S_IFREG)", PATH),
    "os.path.isdir": entry(BOOL, "tt_path_stat({0}, S_IFDIR)", PATH),
    "os.path.basename": entry(STR, "tt_path_basename({0})", arg("p", STR)),
    "os.path.dirname": entry(STR, "tt_path_dirname({0})", arg("p", STR)),
    "os.path.splitext": replace(entry(TupleT((STR, STR)), "tt_os_splitext({0})", arg("p", STR)), helper=splitext),
    "os.path.split": replace(entry(TupleT((STR, STR)), "tt_os_split({0})", arg("p", STR)), helper=split),
    "os.fspath": entry(STR, "tt_copy_str({0})", arg("path", STR)),
    "os.path.normcase": entry(STR, "tt_copy_str({0})", arg("s", STR)),
    "os.path.isabs": entry(BOOL, "tt_path_isabs({0})", arg("s", STR)),
    "os.path.lexists": entry(BOOL, "tt_path_stat({0}, TT_ANY_LINK)", PATH),
    "os.path.getsize": with_files(entry(INT, "tt_fs_size({0}, {line})", FILENAME)),
    "os.path.getatime": with_files(entry(FLOAT, "tt_fs_time({0}, 7, {line})", FILENAME)),
    "os.path.getmtime": with_files(entry(FLOAT, "tt_fs_time({0}, 9, {line})", FILENAME)),
    "os.path.getctime": with_files(entry(FLOAT, "tt_fs_time({0}, 11, {line})", FILENAME)),
    "os.path.samefile": with_files(entry(BOOL, "tt_fs_samefile({0}, {1}, {line})", passed("f1"), passed("f2"))),
}
PLATFORM = (
    *("F_OK", "R_OK", "W_OK", "X_OK"),
    *("O_RDONLY", "O_WRONLY", "O_RDWR", "O_APPEND", "O_CREAT", "O_EXCL", "O_TRUNC", "O_NONBLOCK", "O_SYNC"),
    *("EX_OK", "EX_USAGE", "EX_DATAERR", "EX_NOINPUT", "EX_UNAVAILABLE", "EX_SOFTWARE", "EX_OSERR", "EX_IOERR"),
    *("EX_TEMPFAIL", "EX_NOPERM", "EX_CONFIG"),
)
CONSTANTS: dict[str, ConstantValue] = {
    "os.sep": "/",
    "os.name": "posix",
    "os.curdir": ".",
    "os.pardir": "..",
    "os.extsep": ".",
    "os.pathsep": ":",
    "os.linesep": "\n",
    "os.devnull": "/dev/null",
    "os.path.sep": "/",
    "os.path.curdir": ".",
    "os.path.pardir": "..",
    "os.path.extsep": ".",
    "os.path.pathsep": ":",
    "os.path.devnull": "/dev/null",
    "os.SEEK_SET": 0,
    "os.SEEK_CUR": 1,
    "os.SEEK_END": 2,
    **{f"os.{name}": getattr(os, name) for name in PLATFORM},
}
