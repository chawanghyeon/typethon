from pathlib import Path, PurePath, PosixPath, PurePosixPath


def shown(p: PurePath) -> str:
    return p.name


def told(p: str | Path) -> str:
    if isinstance(p, Path):
        return "path " + p.name
    return p


def also(p: str | Path | None) -> Path:
    return Path(p) if p else Path("none")


def main() -> None:
    p = Path("a/b")
    print(type(p).__name__)
    print(shown(PurePath(p)), told(p), told("x"), also("q"), also(p), also(None))
    print(PosixPath("a") == Path("a"), PurePosixPath("a"), repr(PurePosixPath("b")))
    print(p.parents[:1])
    print(f"{p!s:>10}|", "%s" % p, str(p).upper())


if __name__ == "__main__":
    main()
