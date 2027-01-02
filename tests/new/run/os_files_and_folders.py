import os
import os.path
import sys

BASE = f"/tmp/typethon_os_files_{os.getpid()}"


def under(path: str) -> str:
    return path[len(BASE) :]


def written(name: str, text: str) -> str:
    path = os.path.join(BASE, name)
    with open(path, "w") as file:
        file.write(text)
    return path


def told(error: OSError) -> str:
    return f"{type(error).__name__} {str(error).replace(BASE, '')}"


def folders() -> None:
    os.makedirs(os.path.join(BASE, "a/deep/er"), exist_ok=True)
    os.makedirs(os.path.join(BASE, "a/deep"), exist_ok=True)
    os.mkdir(BASE + "/b")
    written("a/one.txt", "1")
    written("b/two.txt", "22")
    os.symlink("a", BASE + "/to_a")
    for root, dirs, files in os.walk(BASE):
        dirs.sort()
        print(under(root), dirs, sorted(files))
        if "deep" in dirs:
            dirs.remove("deep")
    print([under(root) for root, _, _ in os.walk(BASE, topdown=False)][-1:])
    print(sorted(under(root) for root, _, _ in os.walk(BASE, followlinks=True)))
    print(sorted(os.listdir(BASE)), next(os.walk(BASE + "/b"))[2])
    os.walk(BASE + "/none", onerror=lambda error: print("never read"))
    for _ in os.walk(BASE + "/none", onerror=lambda error: print(told(error))):
        print("never")


def entries() -> None:
    with os.scandir(BASE) as found:
        for entry in sorted(found, key=lambda entry: entry.name):
            shown = (entry.is_dir(), entry.is_file(), entry.is_symlink(), entry.is_dir(follow_symlinks=False))
            print(entry, under(entry.path), shown, entry.stat().st_size > 0)


def errors() -> None:
    try:
        os.mkdir(BASE + "/b")
    except FileExistsError as e:
        print(told(e))
    try:
        os.rename(BASE + "/none", BASE + "/other")
    except FileNotFoundError as e:
        print(told(e), e.filename2 == BASE + "/other")
    try:
        os.makedirs(BASE + "/b/two.txt/x")
    except NotADirectoryError as e:
        print(told(e))
    try:
        os.rmdir(BASE + "/b")
    except OSError as e:
        print(told(e))
    try:
        os.kill(2**40, 0)
    except OverflowError as e:
        print(e)


def one_file() -> None:
    path = written("c.txt", "hello")
    os.chmod(path, 0o640)
    known = os.stat(path)
    print(oct(known.st_mode), known.st_size, known.st_nlink, known.st_uid == os.getuid())
    os.utime(path, (1000.5, 2000.25))
    print(os.path.getatime(path), os.path.getmtime(path), os.stat(path).st_mtime_ns)
    os.utime(path, ns=(5, 1_000_000_007))
    print(os.stat(path).st_mtime_ns)
    os.link(path, BASE + "/d.txt")
    print(os.path.samefile(path, BASE + "/d.txt"), os.stat(path).st_nlink)
    os.truncate(path, 2)
    os.replace(path, BASE + "/e.txt")
    print(os.path.exists(path), os.path.getsize(BASE + "/d.txt"), os.access(BASE + "/e.txt", os.X_OK))
    print(os.readlink(BASE + "/to_a"), os.path.islink(BASE + "/to_a"), os.path.isdir(BASE + "/to_a"))


def numbers() -> None:
    file = os.open(BASE + "/raw", os.O_RDWR | os.O_CREAT | os.O_TRUNC, 0o600)
    print(os.write(file, b"abcdef"), os.isatty(file))
    os.fsync(file)
    again = os.dup(file)
    os.close(file)
    os.close(again)
    reads, writes = os.pipe()
    os.write(writes, b"through")
    os.close(writes)
    print(os.read(reads, 3), os.read(reads, 100), os.read(reads, 100))
    os.close(reads)
    try:
        os.close(reads)
    except OSError as e:
        print(e)
    with os.fdopen(os.open(BASE + "/raw", os.O_RDONLY)) as text:
        print(text.read())
    with os.fdopen(os.open(BASE + "/raw", os.O_RDONLY), "rb") as data:
        print(data.read(2))


def paths() -> None:
    for path in ("/a/b.tar.gz", "a/", "", "/", "//x", ".hidden", "a/..b/c.", "///x/../../y/./z"):
        parts = (os.path.split(path), os.path.splitext(path), os.path.normpath(path), os.path.basename(path))
        print(repr(path), *parts, os.path.dirname(path), os.path.isabs(path))
    print(os.path.relpath("/a/b/c", "/a/d"), os.path.relpath("/a", "/a"), os.path.commonpath(["/a/b", "/a/c/d"]))
    print(os.path.commonprefix(["abcd", "abxy"]), os.path.join("a", "", "b"), os.path.join("a/", "b", ""))
    os.environ["TT_PLACE"] = "here"
    print(os.path.expandvars("$TT_PLACE/${TT_PLACE}x/$TT_NONE/$"), os.path.expanduser("a~"))
    print(under(os.path.realpath(BASE + "/to_a/one.txt"))[-10:], os.path.expanduser("~") == os.environ["HOME"])
    for given in (list[str](), ["/a", "b"]):
        try:
            os.path.commonpath(given)
        except ValueError as e:
            print(e)


def removed() -> None:
    for root, folders, files in os.walk(BASE, topdown=False):
        for name in files:
            os.remove(os.path.join(root, name))
        for name in folders:
            path = os.path.join(root, name)
            if os.path.islink(path):
                os.unlink(path)
            else:
                os.rmdir(path)
    os.rmdir(BASE)
    print(os.path.exists(BASE), os.path.lexists(BASE))


def main() -> None:
    folders()
    entries()
    errors()
    one_file()
    numbers()
    paths()
    removed()
    print(os.system("exit 3") >> 8, os.waitstatus_to_exitcode(os.system("exit 3")), len(os.urandom(5)))
    print(os.strerror(2), os.fspath("a"), os.sep, os.linesep == "\n", os.getpgid(0) == os.getpgrp())
    print(os.environ.get("TT_PLACE"), sys.platform in ("darwin", "linux"))


if __name__ == "__main__":
    main()
