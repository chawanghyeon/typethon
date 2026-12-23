import fnmatch
import glob
import tempfile
from pathlib import Path


def main() -> None:
    name = "a" * 60
    many = "*a" * 25
    print(fnmatch.fnmatchcase(name, many + "*b"), fnmatch.fnmatchcase(name, many), fnmatch.fnmatchcase("a" * 24, many))
    print(fnmatch.fnmatchcase("abcabcabd", "*abd"), fnmatch.fnmatchcase("abcabcabd", "a*b?abd"))
    print(
        fnmatch.fnmatchcase("x1y22z", "*[0-9]*[0-9][0-9]?"), fnmatch.fnmatchcase("", "**"), fnmatch.fnmatchcase("", "?")
    )
    print(fnmatch.fnmatchcase("abc", "*b"), fnmatch.fnmatchcase("abc", "*c*"), fnmatch.fnmatchcase("abc", "abc*"))
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / name).write_text("")
        print(len(glob.glob(many + "*b", root_dir=folder)), glob.glob(many, root_dir=folder) == [name])


if __name__ == "__main__":
    main()
