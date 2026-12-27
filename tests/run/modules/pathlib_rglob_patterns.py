import tempfile
from pathlib import Path


def shown(found: list[Path], root: Path) -> list[str]:
    return sorted(str(p.relative_to(root)) for p in found)


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root / "a" / "b").mkdir(parents=True)
        (root / "a" / "b" / "c.txt").write_text("c")
        print(shown(list(root.rglob("*.txt")), root), shown(list(root.rglob("b/*")), root))
        print(shown(list(root.rglob("")), root))
        for pattern in ("/etc/hosts", "/"):
            try:
                print(len(list(root.rglob(pattern))))
            except NotImplementedError as e:
                print(e)


if __name__ == "__main__":
    main()
