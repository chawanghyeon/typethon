from pathlib import Path


def main() -> None:
    p = Path("a")
    print(p.stat())
    print(p.suffix())


if __name__ == "__main__":
    main()
