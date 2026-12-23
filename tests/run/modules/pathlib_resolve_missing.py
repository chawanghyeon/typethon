import tempfile
from pathlib import Path


def shown(base: Path, path: Path) -> str:
    found = path.resolve()
    return str(found.relative_to(base)) if found.is_relative_to(base) else "outside"


def strictly(path: Path) -> str:
    try:
        return path.resolve(strict=True).name
    except FileNotFoundError:
        return "missing"
    except (OSError, RuntimeError):
        return "loop"


def main() -> None:
    with tempfile.TemporaryDirectory() as name:
        root = Path(name).resolve()
        served = root / "served"
        (served / "inside").mkdir(parents=True)
        (root / "secret.txt").write_text("secret")
        escape = served / "missing" / ".." / ".." / "secret.txt"
        print(shown(served, escape), shown(root, escape))
        print(shown(root, served / "missing" / "deeper" / ".." / "a.txt"))
        (served / "link").symlink_to(served / "inside")
        (served / "gone").symlink_to("../other/gone")
        print(shown(root, served / "link" / ".." / "b.txt"), shown(root, served / "gone" / ".." / "c.txt"))
        (root / "first").symlink_to("second")
        (root / "second").symlink_to("first")
        print(strictly(root / "first"), strictly(served / "nothing"), strictly(served / "link"))


if __name__ == "__main__":
    main()
