import shutil
import tempfile
from pathlib import Path


def copies(root: Path) -> None:
    (root / "a.txt").write_text("alpha")
    shutil.copyfile(str(root / "a.txt"), str(root / "b.txt"))
    print((root / "b.txt").read_text())
    (root / "sub").mkdir()
    target = shutil.copy(str(root / "a.txt"), str(root / "sub"))
    print(Path(target).name, Path(target).read_text())
    (root / "a.txt").chmod(0o600)
    shutil.copy2(str(root / "a.txt"), str(root / "c.txt"))
    print((root / "c.txt").read_text())
    try:
        shutil.copyfile(str(root / "a.txt"), str(root / "a.txt"))
    except shutil.SameFileError:
        print("same file")
    try:
        shutil.copyfile(str(root / "sub"), str(root / "d.txt"))
    except IsADirectoryError:
        print("is a directory")


def trees(root: Path) -> None:
    tree = root / "tree"
    (tree / "one" / "two").mkdir(parents=True)
    (tree / "top.txt").write_text("top")
    (tree / "one" / "mid.txt").write_text("mid")
    (tree / "one" / "two" / "low.txt").write_text("low")
    shutil.copytree(str(tree), str(root / "copy"))
    print(sorted([str(q.relative_to(root / "copy")) for q in (root / "copy").rglob("*")]))
    try:
        shutil.copytree(str(tree), str(root / "copy"))
    except FileExistsError:
        print("target exists")
    (tree / "extra.txt").write_text("extra")
    shutil.copytree(str(tree), str(root / "copy"), dirs_exist_ok=True)
    print((root / "copy" / "extra.txt").read_text())
    shutil.move(str(root / "copy"), str(root / "moved"))
    print((root / "copy").exists(), (root / "moved" / "one" / "mid.txt").read_text())
    try:
        shutil.move(str(tree / "top.txt"), str(root / "moved"))
    except shutil.Error as e:
        print(str(e).endswith("already exists"))
    (tree / "late.txt").write_text("late")
    shutil.move(str(tree / "late.txt"), str(root / "moved"))
    print((tree / "late.txt").exists(), (root / "moved" / "late.txt").exists())
    shutil.rmtree(str(root / "moved"))
    print((root / "moved").exists())
    shutil.rmtree(str(root / "never"), ignore_errors=True)
    try:
        shutil.rmtree("/typethon_no_such_dir/z")
    except FileNotFoundError as e:
        print(e)


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        print(root.is_dir(), root.name.startswith("tmp"), root.is_absolute())
        copies(root)
        trees(root)
    print(Path(tmp).exists())
    other = tempfile.mkdtemp(prefix="tt_", suffix="_x")
    print(Path(other).name.startswith("tt_"), Path(other).name.endswith("_x"), Path(other).is_dir())
    shutil.rmtree(other)
    print(Path(other).exists())
    kept = tempfile.TemporaryDirectory(prefix="keep_")
    print(Path(kept.name).is_dir())
    kept.cleanup()
    print(Path(kept.name).exists())
    print(tempfile.gettempprefix(), Path(tempfile.gettempdir()).is_dir())
    print(shutil.which("sh") is not None, shutil.which("typethon_no_such_command"))


if __name__ == "__main__":
    main()
