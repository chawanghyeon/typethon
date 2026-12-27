import tempfile
from pathlib import Path


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        for name in ("b.txt", "a.txt"):
            (Path(folder) / name).write_text(name)
        print(sorted(p.name for p in Path(folder).iterdir()))


if __name__ == "__main__":
    main()
