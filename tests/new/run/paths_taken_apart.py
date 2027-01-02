from pathlib import Path, PurePath


def main() -> None:
    p = Path("/a//b/./c.tar.gz")
    print(p, repr(p), p.name, p.stem, p.suffix, p.suffixes, p.parent, p.parts, p.anchor)
    print(p / "x", "lead" / Path("y"), Path(), Path("."), Path("a", "b", "/c"), Path("a") / Path("b"))
    print(list(p.parents), p.parents[0], len(p.parents), p.parents)
    print(p.with_suffix(".txt"), p.with_name("q"), p.with_stem("r"), p == Path("/a/b/c.tar.gz"))
    print({Path("a"): 1}[Path("a")], sorted([Path("b"), Path("a/b"), Path("a-b"), Path("a")]))
    print(PurePath("x/y") < PurePath("x/z"), repr(PurePath("x") / "y"))
    print(p.relative_to("/a"), p.is_relative_to("/a/b"))
    print(p.match("*.gz"), p.match("b/*"), p.as_uri(), hash(p) == hash(Path("/a/b/c.tar.gz")))


if __name__ == "__main__":
    main()
