import glob
import os
import tempfile
from fnmatch import filter, fnmatch, fnmatchcase
from pathlib import Path


def main() -> None:
    with tempfile.TemporaryDirectory() as root:
        for name in ("a.py", "b.txt", ".hidden", "one/c.py", "one/two/d.py", "one/.x/e.py"):
            path = Path(root) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name)
        for pattern in ("*", "*.py", "*/", "**", "**/*.py", "one/**", "**/", ".*", "one/c.py", "one/no", "[!a]*.txt"):
            for deep in (False, True):
                print(pattern, deep, sorted(glob.glob(pattern, root_dir=root, recursive=deep)))
        print(sorted(glob.glob("**/*.py", root_dir=root, recursive=True, include_hidden=True)))
        print([os.path.basename(path) for path in glob.iglob(f"{root}/*.txt")])
        lazily = glob.iglob(f"{root}/*/c.py")
        os.remove(f"{root}/one/c.py")
        print(list(lazily))
    print(glob.escape("a[1]?.py"), glob.has_magic("a*"), glob.has_magic("a"))
    print(fnmatch("log7", "log[0-9]"), fnmatchcase("A", "a"), filter(["a.py", "b.txt"], "*.py"))
    print([name for name in "ax!-c" if fnmatch(name, "[z-a!-c]")], fnmatch("-", "[!a-]"), fnmatch("]", "[]a]"))


if __name__ == "__main__":
    main()
