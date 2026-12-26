import os
import shutil
import tempfile
from collections.abc import Callable


def tried(call: Callable[[], None]) -> str:
    try:
        call()
    except OSError as e:
        return f"{type(e).__name__} {e}"
    return "fine"


def removed(path: str) -> str:
    return tried(lambda: shutil.rmtree(path))


def cleaned(base: str, mode: int, top: bool) -> str:
    held = tempfile.TemporaryDirectory(dir=base)
    os.makedirs(held.name + "/x/y")
    with open(held.name + "/x/f", "w") as f:
        f.write("x")
    os.chmod(held.name if top else held.name + "/x", mode)
    return f"{tried(held.cleanup)} {os.path.exists(held.name)}"


def main() -> None:
    with tempfile.TemporaryDirectory() as base:
        os.chdir(base)
        os.makedirs("a/b/c")
        os.chmod("a/b", 0o500)
        print(removed("a"))
        os.chmod("a/b", 0o000)
        print(removed("a"), os.path.exists("a"))
        shutil.rmtree("a", ignore_errors=True)
        os.chmod("a/b", 0o700)
        os.makedirs("outside/kept")
        os.symlink("nowhere", "dangling")
        os.symlink("../outside", "a/link")
        with open("file", "w") as f:
            f.write("x")
        for name in ("dangling", "file", "missing", "a"):
            print(name, removed(name))
        os.symlink("outside", "link")
        shutil.rmtree("link", ignore_errors=True)
        print(sorted(os.listdir(".")), os.listdir("outside"))
        for mode in (0o500, 0o000):
            print(cleaned(base, mode, False), cleaned(base, mode, True))
        os.chdir("/")


if __name__ == "__main__":
    main()
