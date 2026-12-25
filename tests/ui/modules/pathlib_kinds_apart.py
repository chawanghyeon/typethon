from pathlib import Path, PurePath


def shown(p: PurePath) -> str:
    return p.name


def main() -> None:
    p = Path("a/b")
    print(shown(p))
    print(isinstance(p, PurePath))
    p.copy("c")
    p.move("d")


if __name__ == "__main__":
    main()
