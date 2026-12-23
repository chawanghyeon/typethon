import os
import os.path
import shutil
from os import getcwd, path
from pathlib import Path

BASE = f"/tmp/typethon_os_path_more_{os.getpid()}"


def put(name: str, text: str) -> str:
    full = os.path.join(BASE, name)
    with open(full, "w") as f:
        f.write(text)
    return full


def measured() -> None:
    small, large = put("small", "1"), put("large", "12345")
    print(os.path.getsize(small), os.path.getsize(large), os.path.getsize(BASE) > 0)
    print([os.path.basename(p) for p in sorted([large, small], key=os.path.getsize)])
    print(os.path.getmtime(small) == os.stat(small).st_mtime, os.path.getmtime(small) > 1.6e9)
    print(os.path.getatime(small) > 1.6e9, os.path.getctime(small) > 1.6e9)
    print(Path(small).stat().st_size, Path(large).stat().st_mtime == os.path.getmtime(large))
    print(Path(small).lstat().st_ino == Path(small).stat(follow_symlinks=False).st_ino)
    print(os.path.samefile(small, os.path.join(BASE, ".", "small")), os.path.samefile(small, large))
    for missing in ("/no/such/file", ""):
        try:
            print(os.path.getsize(missing))
        except FileNotFoundError as e:
            print(e)
    try:
        print(os.path.getmtime("/no/such/file"))
    except OSError as e:
        print(e)
    try:
        print(os.path.samefile(small, "/no/such/file"))
    except OSError as e:
        print(e)
    try:
        print(Path("/no/such/file").stat().st_size)
    except OSError as e:
        print(e)


def split_texts() -> None:
    for text in ["a/b/c", "/a", "/", "//", "a//b", "a/b/", "c", "", "///a"]:
        head, tail = os.path.split(text)
        print(repr(head), repr(tail), os.path.isabs(text))


def normal() -> None:
    for text in ["", ".", "a/../b", "../a/..", "/../a", "//a/b", "///a//b/"]:
        print(repr(os.path.normpath(text)))
    for text in ["a/./b/", "a/b/../../..", "/", "//", "../../a", "é/../ü"]:
        print(repr(os.path.normpath(text)))
    print(os.path.abspath("x/../y") == os.path.join(getcwd(), "y"), path.abspath("") == getcwd())
    print(path.abspath("/a/./b/.."))


def relative() -> None:
    print(os.path.relpath("/a/b/c", "/a/d"), os.path.relpath("/a/b", "/a/b"), os.path.relpath("/a", start="/a/b/c"))
    print(os.path.relpath("x/y"), os.path.relpath("x", "y/z"), os.path.relpath("/", "/a"))
    try:
        print(os.path.relpath(""))
    except ValueError as e:
        print(e)


def common() -> None:
    print(os.path.commonpath(["/usr/lib", "/usr/local/lib", "/usr/./bin"]), repr(os.path.commonpath(["a/b", "c"])))
    print(os.path.commonpath(["a/b/c", "a/b"]), os.path.commonpath(["/a", "/b"]), os.path.commonpath(["a//b/"]))
    refused: list[list[str]] = [["/a", "b"], []]
    for paths in refused:
        try:
            print(os.path.commonpath(paths))
        except ValueError as e:
            print(e)


def real() -> None:
    top = os.path.realpath(BASE)
    os.mkdir(os.path.join(BASE, "dir"))
    put("dir/file", "x")
    os.symlink("dir", os.path.join(BASE, "to_dir"))
    os.symlink("to_dir/file", os.path.join(BASE, "to_file"))
    os.symlink("loop_b", os.path.join(BASE, "loop_a"))
    os.symlink("loop_a", os.path.join(BASE, "loop_b"))
    os.symlink("nothing", os.path.join(BASE, "dangling"))
    for name in ["to_dir/file", "to_file", "to_dir/..", "dir/../to_dir/./file", "missing/../dir", "loop_a", "dangling"]:
        print(name, os.path.realpath(os.path.join(BASE, name))[len(top) :])
    print(os.path.realpath("no_such_name") == os.path.join(os.path.realpath("."), "no_such_name"))
    print(os.path.lexists(os.path.join(BASE, "dangling")), os.path.exists(os.path.join(BASE, "dangling")))


def folders() -> None:
    made = os.path.join(BASE, "made")
    os.mkdir(made, 0o700)
    print(os.path.isdir(made), os.stat(made).st_mode & 0o777)
    os.chmod(made, 0o750)
    print(os.stat(made).st_mode & 0o777)
    try:
        os.mkdir(made)
    except FileExistsError as e:
        print(str(e).replace(BASE, "BASE"))
    os.rmdir(made)
    try:
        os.rmdir(made)
    except FileNotFoundError as e:
        print(str(e).replace(BASE, "BASE"))
    os.unlink(put("gone", ""))
    print(os.path.exists(os.path.join(BASE, "gone")))


def home() -> None:
    print(os.path.expanduser("~") == os.getenv("HOME"), os.path.expanduser("~/x").endswith("/x"))
    print(os.path.expanduser("a/~"), os.path.expanduser("~no_such_user/x"))


def main() -> None:
    shutil.rmtree(BASE, ignore_errors=True)
    os.makedirs(BASE)
    measured()
    split_texts()
    normal()
    relative()
    common()
    real()
    folders()
    home()
    shutil.rmtree(BASE)


if __name__ == "__main__":
    main()
