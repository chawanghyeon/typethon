import shutil
import tempfile
from pathlib import Path


def listing(root: Path) -> list[str]:
    return sorted([str(p.relative_to(root)) for p in root.rglob("*")])


def main() -> None:
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        tree = root / "tree"
        (tree / "sub").mkdir(parents=True)
        (tree / "a.txt").write_text("a")
        try:
            shutil.move(str(tree), str(tree / "sub"))
        except shutil.Error as e:
            print(
                str(e).startswith("Cannot move a directory"),
                str(e).endswith("into itself '" + str(tree / "sub") + "'."),
            )
        try:
            shutil.move(str(tree), str(tree / "new"))
        except shutil.Error as e:
            print(str(e).startswith("Cannot move a directory"))
        shutil.move(str(tree), str(tree))
        print(listing(root))
        shutil.copytree(str(tree), str(tree / "copy"))
        print(listing(root))
        shutil.copytree(str(tree / "sub"), str(root / "made" / "by" / "copy"))
        print((root / "made" / "by" / "copy").is_dir())
        try:
            shutil.copytree(str(tree / "a.txt"), str(root / "from_file"))
        except NotADirectoryError:
            print("not a directory", (root / "from_file").exists())
        try:
            shutil.copytree(str(tree), str(tree / "a.txt"), dirs_exist_ok=True)
        except FileExistsError:
            print("a file is there")


if __name__ == "__main__":
    main()
