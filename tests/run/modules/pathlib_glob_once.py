import tempfile
from pathlib import Path


def main() -> None:
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        (root / "x" / "y" / "z").mkdir(parents=True)
        for text in ["top.py", "x/a.py", "x/y/b.py", "x/y/z/c.py"]:
            (root / text).write_text("")
        print(sorted([str(p.relative_to(root)) for p in root.rglob("**/*.py")]))
        print(sorted([str(p.relative_to(root)) for p in root.glob("**/**/*.py")]))
        print(sorted([str(p.relative_to(root)) for p in root.glob("**/y/**/*.py")]))


if __name__ == "__main__":
    main()
