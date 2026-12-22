import fnmatch
import glob
import os

BASE = "/tmp/typethon_glob_fnmatch"


def touch(path: str) -> None:
    with open(path, "w") as f:
        f.write("x")


def names() -> None:
    print(fnmatch.fnmatchcase("data.csv", "*.csv"), fnmatch.fnmatchcase("Data.CSV", "*.csv"))
    print(fnmatch.fnmatch("a1", "a[0-9]"), fnmatch.fnmatch("ab", "a[!0-9]"), fnmatch.fnmatch("a?", "a[?]"))
    print(fnmatch.fnmatchcase("abc", "a*c"), fnmatch.fnmatchcase("abc", "a?c"), fnmatch.fnmatchcase("ac", "a?c"))
    print(fnmatch.filter(["a.py", "b.txt", "c.py", ".d.py"], "*.py"))
    print(glob.has_magic("a*"), glob.has_magic("plain"), glob.escape("a*b[c]?"))


def tree() -> None:
    os.makedirs(os.path.join(BASE, "sub", "deep"), exist_ok=True)
    for name in ["a.txt", "b.txt", "c.py", ".hidden.txt", "sub/d.txt", "sub/e.py", "sub/deep/f.txt"]:
        touch(os.path.join(BASE, name))
    here = BASE + "/"
    print(sorted(glob.glob(here + "*.txt")))
    print(sorted(glob.glob(here + "*")))
    print(sorted(glob.glob(here + "?.txt")), sorted(glob.glob(here + "[ab].txt")))
    print(sorted(glob.glob(here + "*/*.txt")), sorted(glob.glob(here + "nothing*")))
    print(sorted(glob.glob(here + "**/*.txt")))
    print(sorted(glob.glob(here + "**/*.txt", recursive=True)))
    print(sorted(glob.glob(here + "**", recursive=True)))
    print(sorted(glob.glob(here + "*.txt", include_hidden=True)))
    print(sorted(glob.glob("*.txt", root_dir=BASE)), sorted(glob.glob("**/", root_dir=BASE, recursive=True)))
    print(sorted(glob.iglob(here + "sub/*.py")), glob.glob(here + "c.py"), glob.glob(here + "missing.py"))


def main() -> None:
    names()
    tree()


if __name__ == "__main__":
    main()
