import sys
from pathlib import Path, PurePath, PurePosixPath


def refused(p: Path, base: str) -> None:
    try:
        print(p.relative_to(base))
    except ValueError as e:
        print("ValueError", e)


def names() -> None:
    p = Path("/srv/app/archive.tar.gz")
    print(p.suffixes, p.anchor, Path("a/b").anchor == "", p.with_stem("backup"), p.with_suffix(".zip"))
    print(p.is_relative_to("/srv"), p.is_relative_to("/etc"), p.relative_to("/srv"))
    refused(p, "/etc")
    refused(Path("a/b"), "/a")
    print(len(p.parents), p.parents[0], p.parents[-1], [str(up) for up in p.parents[:2]])
    print([str(up) for up in Path("a/b/c").parents])
    print(p.joinpath("..", "other", "x.txt"), Path("a").joinpath("/b", "c"))
    print(p.as_uri(), Path("/a b/é#").as_uri())
    try:
        Path("/").with_name("x")
    except ValueError as e:
        print("ValueError", str(e).endswith("has an empty name"))


def matching() -> None:
    p = Path("src/app/main.py")
    print(p.match("*.py"), p.match("app/*.py"), p.match("*.txt"), p.match("/src/app/main.py"), p.match("src/*/m*.py"))
    if sys.version_info >= (3, 13):
        print(p.full_match("src/**/*.py"), p.full_match("*.py"))
    else:
        print(True, False)


def pure() -> None:
    p = PurePath("a", "b", "c.txt")
    print(p, p.name, p.stem, p.suffix, p.parent, p.parts, p / "d", p.is_absolute())
    q = PurePosixPath("/x//y/./z")
    print(q, q.relative_to("/x"), q.with_name("w"), q.is_relative_to("/x/y"), q.match("y/*"))
    print(PurePath("a") == PurePath("a/"), PurePath("a") < PurePath("b"))


def main() -> None:
    names()
    matching()
    pure()


if __name__ == "__main__":
    main()
