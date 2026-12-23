import os
import shutil
from os import walk

BASE = f"/tmp/typethon_os_walk_{os.getpid()}"


def tree() -> None:
    shutil.rmtree(BASE, ignore_errors=True)
    for folder in ["a/deep", "b", ".git/objects"]:
        os.makedirs(os.path.join(BASE, folder))
    for name in ["top.txt", "a/one.py", "a/deep/two.py", "b/three.txt", ".git/config"]:
        with open(os.path.join(BASE, name), "w") as f:
            f.write(name)
    os.symlink(os.path.join(BASE, "a"), os.path.join(BASE, "b", "loop"))


def every(followlinks: bool) -> list[str]:
    found: list[str] = []
    for root, _, files in os.walk(BASE, followlinks=followlinks):
        for name in files:
            found.append(os.path.join(root, name)[len(BASE) :])
    return sorted(found)


def pruned() -> None:
    for root, dirs, files in walk(BASE):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        if root.endswith("deep"):
            continue
        print(root[len(BASE) :], dirs, sorted(files))


def stopped() -> str:
    for root, dirs, _ in os.walk(BASE, topdown=True):
        dirs.sort(reverse=True)
        if root.endswith("/a"):
            return "a comes last"
        if root != BASE:
            dirs.clear()
    else:  # noqa: PLW0120
        print("not reached")
    return "missing"


def from_below() -> None:
    order = [root[len(BASE) :] for root, _, _ in os.walk(BASE, topdown=False)]
    print(len(order), repr(order[-1]), order.index("/a/deep") < order.index("/a"))


def scanned() -> None:
    kinds: dict[str, str] = {}
    for entry in os.scandir(BASE):
        kinds[entry.name] = "dir" if entry.is_dir() else "file" if entry.is_file() else "other"
    print(sorted(kinds.items()))
    with os.scandir(os.path.join(BASE, "b")) as entries:
        for e in entries:
            if e.is_symlink():
                print(e.name, e.path[len(BASE) :], e.is_dir(), e.is_dir(follow_symlinks=False))
            else:
                print(e.name, e.stat().st_size)
    print(sum(e.stat().st_size for e in os.scandir(os.path.join(BASE, "a", "deep"))))


def measured() -> None:
    path = os.path.join(BASE, "top.txt")
    st = os.stat(path)
    print(st.st_size, st.st_mode & 0o170000 == 0o100000, st.st_nlink, st.st_uid == os.stat(BASE).st_uid)
    print(st.st_mtime > 1.6e9, abs(st.st_mtime_ns / 1e9 - st.st_mtime) < 1e-3)
    link = os.path.join(BASE, "b", "loop")
    print(os.stat(link).st_ino == os.stat(os.path.join(BASE, "a")).st_ino)
    print(os.lstat(link).st_mode & 0o170000 == 0o120000, os.stat(link, follow_symlinks=False).st_size > 0)
    try:
        print(os.stat("/no/such/file").st_size)
    except FileNotFoundError as e:
        print(e)


def main() -> None:
    tree()
    print(every(False))
    print(every(True))
    pruned()
    print(stopped())
    from_below()
    scanned()
    measured()
    for root, _, _ in os.walk("/no/such/folder"):
        print("never", root)
    try:
        for entry in os.scandir("/no/such/folder"):
            print("never", entry.name)
    except FileNotFoundError as e:
        print(e)
    shutil.rmtree(BASE)


if __name__ == "__main__":
    main()
