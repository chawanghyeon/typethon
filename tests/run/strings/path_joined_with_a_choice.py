from pathlib import Path


def moved(inside: Path, target: Path, suffix: str | None = None) -> Path:
    return target / (inside.with_suffix(suffix) if suffix is not None else inside)


def main() -> None:
    print(moved(Path("a.txt"), Path("/x"), ".md"), moved(Path("a.txt"), Path("/x")))


if __name__ == "__main__":
    main()
