from pathlib import Path


def show(p: Path) -> None:
    print(str(p), p.name, p.stem, p.suffix, p.suffixes, str(p.parent), p.parts, p.is_absolute())


def edits(p: Path) -> None:
    print(p.with_suffix(".md"), p.with_suffix(""), p.with_name("other.bin"), p.with_stem("summary"))
    print(p.joinpath("x", "y"), p / "z" / "w.txt", p / "/abs")


def main() -> None:
    show(Path("a/b/c.tar.gz"))
    show(Path("/usr/lib/libc.so"))
    show(Path("./x//y/./z.txt"))
    show(Path("."))
    show(Path("/"))
    show(Path("//a/b"))
    show(Path("name"))
    show(Path(".hidden"))
    show(Path("a.b.c/"))
    show(Path("a", "b", "/c", "d"))
    show(Path())
    edits(Path("/tmp/x/report.final.txt"))
    edits(Path("rel/file.tar.gz"))
    print([str(q) for q in Path("/a/b/c").parents])
    print([str(q) for q in Path("a/b").parents])
    print(Path("/a/b/c").relative_to("/a"), Path("a/b").is_relative_to("a"), Path("a/b").is_relative_to("c"))
    try:
        Path("/a/b").relative_to("/c")
    except ValueError:
        print("not relative")
    try:
        Path("/").with_name("x")
    except ValueError as e:
        print(e)
    try:
        Path("a.txt").with_suffix("txt")
    except ValueError as e:
        print(e)
    print(Path("a/b") == Path("a//b/"), Path("a") != Path("b"), Path("a") < Path("b"), Path("b") >= Path("a"))
    seen: set[Path] = set()
    seen.add(Path("x/y"))
    print(Path("x/./y") in seen, len(seen))
    by_path: dict[Path, int] = {Path("k"): 1}
    by_path[Path("./k")] += 1
    print(by_path[Path("k")], len(by_path))
    print([str(q) for q in sorted([Path("b"), Path("a"), Path("c/d")])])
    print(Path("src/main.py").match("*.py"), Path("src/main.py").match("src/*.py"), Path("/src/main.py").match("/*.py"))
    print(f"{Path('a/b')} and {Path('c')}")
    print(Path("a/b").as_posix(), len(str(Path("a/b"))))


if __name__ == "__main__":
    main()
