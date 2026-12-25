from pathlib import Path


def main() -> None:
    p = Path("a")
    print(p.with_segments("b"))
    print(p.suffix())


if __name__ == "__main__":
    main()
