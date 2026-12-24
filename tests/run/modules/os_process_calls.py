import os
import shutil
from pathlib import Path

BASE = f"/tmp/typethon_os_process_{os.getpid()}"


def put(name: str, text: str) -> str:
    path = os.path.join(BASE, name)
    with open(path, "w") as f:
        f.write(text)
    return path


def told(e: OSError) -> str:
    return str(e).replace(BASE, "BASE")


def identity() -> None:
    print(os.getuid() == os.stat(BASE).st_uid, os.geteuid() == os.getuid(), os.getgid() == os.getegid())
    print(os.getppid() >= 0, os.getpgid(0) == os.getpgrp(), os.getsid(0) == os.getsid(os.getpid()))
    cores = os.cpu_count()
    print(cores is not None and cores >= 1)
    print(os.strerror(2))
    try:
        os.getpgid(99999999)
    except OSError as e:
        print(e.errno == 3)


def folders() -> None:
    before = os.getcwd()
    os.chdir(BASE)
    print(os.path.realpath(os.getcwd()) == os.path.realpath(BASE), os.path.exists("one"))
    try:
        os.chdir("missing")
    except FileNotFoundError as e:
        print(e)
    os.chdir(before)
    print(os.getcwd() == before)


def masks() -> None:
    was = os.umask(0o027)
    path = put("masked", "")
    print(oct(os.stat(path).st_mode & 0o777), oct(os.umask(was)))


def access() -> None:
    path = put("one", "1")
    os.chmod(path, 0o600)
    print(os.access(path, os.F_OK), os.access(path, os.R_OK | os.W_OK), os.access(path, os.X_OK))
    print(os.access(os.path.join(BASE, "none"), os.F_OK), os.path.normcase("A/b"), os.path.samefile(path, path))


def times() -> None:
    path = put("timed", "")
    os.utime(path, (1000.25, 2000.5))
    print(os.path.getatime(path), os.path.getmtime(path))
    held: tuple[float, float] | None = (0.0, 1e9)
    os.utime(path, held)
    print(os.stat(path).st_mtime_ns)
    os.utime(path, None)
    print(os.path.getmtime(path) > 1.6e9)
    os.utime(path)
    try:
        os.utime(os.path.join(BASE, "none"), times=(1.0, 1.0))
    except FileNotFoundError as e:
        print(told(e))
    try:
        os.utime(path, (float("nan"), 1.0))
    except ValueError as e:
        print(e)


def descriptors() -> None:
    path = os.path.join(BASE, "raw")
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
    print(os.write(fd, b"hello world"), os.isatty(fd))
    os.fsync(fd)
    os.close(fd)
    try:
        os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    except FileExistsError as e:
        print(told(e))
    os.truncate(path, 5)
    with Path(path).open() as f:
        print(f.read())
    fd = os.open(path, os.O_RDONLY)
    print(os.read(fd, 3), os.read(fd, 100), os.read(fd, 100))
    os.close(fd)
    try:
        os.close(fd)
    except OSError as e:
        print(e)
    try:
        os.read(0, -1)
    except OSError as e:
        print(e)


def links() -> None:
    path = put("first", "same")
    os.link(path, os.path.join(BASE, "second"))
    print(os.path.samefile(path, os.path.join(BASE, "second")), os.stat(path).st_nlink)
    try:
        os.link(path, os.path.join(BASE, "second"))
    except FileExistsError as e:
        print(told(e))


def random_bytes() -> None:
    print(len(os.urandom(16)), os.urandom(0), os.urandom(16) != os.urandom(16))
    try:
        os.urandom(-1)
    except ValueError as e:
        print(e)


def texts() -> None:
    home = os.getenv("HOME", "")
    print(os.path.expandvars("$HOME/a") == home + "/a", os.path.expandvars("x${HOME}y") == f"x{home}y")
    for text in ["$", "a$", "$no_such_name/x", "${no_such_name}", "${HOME", "$$", "$-é"]:
        print(os.path.expandvars(text))
    print(os.path.commonprefix(["/usr/lib", "/usr/local"]), repr(os.path.commonprefix(["a", "b"])))  # noqa: RUF071
    empty: list[str] = []
    print(repr(os.path.commonprefix(empty)), os.path.commonprefix(["é1", "é12"]))  # noqa: RUF071


def main() -> None:
    shutil.rmtree(BASE, ignore_errors=True)
    os.makedirs(BASE)
    access()
    identity()
    folders()
    masks()
    times()
    descriptors()
    links()
    random_bytes()
    texts()
    print(os.EX_USAGE, os.EX_OK)
    shutil.rmtree(BASE)


if __name__ == "__main__":
    main()
