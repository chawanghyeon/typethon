import shutil
import tempfile
import zipfile
from pathlib import Path


def listing(root: Path) -> list[str]:
    return sorted(str(p.relative_to(root)) for p in root.rglob("*"))


def main() -> None:
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        (root / "tree" / "sub").mkdir(parents=True)
        (root / "tree" / "a.txt").write_text("alpha")
        (root / "tree" / "sub" / "b.txt").write_text("beta" * 100)
        made = shutil.make_archive(str(root / "out" / "whole"), "zip", str(root / "tree"))
        print(Path(made).relative_to(root))
        with zipfile.ZipFile(made) as archive:
            print(sorted(archive.namelist()), archive.read("a.txt"))
        part = shutil.make_archive(str(root / "part"), "zip", root_dir=str(root), base_dir="tree/sub")
        with zipfile.ZipFile(part) as archive:
            print(archive.namelist())
        shutil.unpack_archive(made, str(root / "back"))
        print(listing(root / "back"), (root / "back" / "sub" / "b.txt").read_text() == "beta" * 100)
        shutil.unpack_archive(part, str(root / "again"), "zip")
        print(listing(root / "again"))
        (root / "bad.zip").write_text("not an archive")
        for path in ("bad.zip", "bad.rar"):
            try:
                shutil.unpack_archive(str(root / path), str(root / "none"))
            except shutil.ReadError as e:
                print(str(e).replace(str(root), ""))
        try:
            shutil.make_archive(str(root / "x"), "zip", str(root / "tree" / "a.txt"))
        except NotADirectoryError:
            print("not a directory")


if __name__ == "__main__":
    main()
