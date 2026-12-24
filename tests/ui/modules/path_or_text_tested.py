from pathlib import Path


def one(path: str | Path) -> str:
    if isinstance(path, str):
        path = Path(path)
    return path.name


def two(path: str | Path) -> str:
    if not isinstance(path, Path):
        path = Path(path)
    return path.name


def three(path: str | Path) -> str:
    p = Path(path) if isinstance(path, str) else path
    return p.name


def four(path: str | Path) -> str:
    p = path if isinstance(path, Path) else Path(path)
    return p.name


def five(x: str | Path | int) -> str:
    if isinstance(x, (str, Path)):
        return str(x)
    return str(x + 1)


def six(x: str | Path | int) -> str:
    if isinstance(x, int):
        return str(x + 1)
    return str(x)


def seven(x: Path | int) -> str:
    if isinstance(x, Path):
        return x.name
    return str(x + 1)


def eight(path: str | Path) -> str:
    if isinstance(path, Path):
        path = str(path)
    return path.upper()


def main() -> None:
    print(one("a/b"), two("a/b"), three(Path("a/b")), four("a/b"), five(3), five(Path("q/r")), six("k"), seven(4))
    print(seven(Path("m/n")), eight(Path("e/f")))


if __name__ == "__main__":
    main()
