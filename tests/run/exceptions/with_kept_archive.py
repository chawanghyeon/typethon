import tarfile
import tempfile
from pathlib import Path


def names(at: Path) -> list[str]:
    try:
        archive = tarfile.open(at, "r:gz")
    except OSError as exc:
        raise RuntimeError(f"bad: {exc}") from exc
    with archive:
        members = archive.getmembers()
        return [m.name for m in members]


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        at = Path(folder) / "a.tar.gz"
        (Path(folder) / "x.txt").write_text("hello")
        with tarfile.open(at, "w:gz") as made:
            made.add(Path(folder) / "x.txt", "x.txt")
        print(names(at))
        try:
            names(Path("missing.tar.gz"))
        except RuntimeError as exc:
            print(exc)


if __name__ == "__main__":
    main()
