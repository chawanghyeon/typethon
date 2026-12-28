import glob
import tempfile
from fnmatch import filter, fnmatch, fnmatchcase
from pathlib import Path, PurePath

NAMES = ["a", "x", "q", "!", "-", "c", "b"]
CLASSES = (
    "[z-a!]",
    "[z-a!x]",
    "[z-a]",
    "[!z-a]",
    "[!z-ax]",
    "[z-a!-c]",
    "[z-a!b-d]",
    "[z-ab-c]",
    "[z-ay-b!q]",
    "[]-!!x]",
    "[a-c!]",
    "[!!]",
    "[a-]",
    "[z-a",
)


def main() -> None:
    for pattern in CLASSES:
        print(pattern, filter(NAMES, pattern))
    print(fnmatchcase("log7", "log[9-0!a]"), fnmatch("loga", "log[9-0!a]"), fnmatchcase("log", "log[9-0]"))
    print(PurePath("dir/log7").match("log[9-0!a]"), PurePath("dir/loga").match("log[9-0!a]"))
    with tempfile.TemporaryDirectory() as folder:
        for name in ["log7", "loga"]:
            (Path(folder) / name).write_text("")
        print(glob.glob("log[9-0!a]", root_dir=folder), [p.name for p in Path(folder).glob("log[9-0!a]")])


if __name__ == "__main__":
    main()
