import shutil
import tempfile
from pathlib import Path


def listing(root: Path) -> list[str]:
    return sorted(str(p.relative_to(root)) for p in root.rglob("*"))


def hidden(folder: str, names: list[str]) -> set[str]:
    return {name for name in names if name.startswith(".")}


def ignored(root: Path) -> None:
    tree = root / "tree"
    (tree / "__pycache__").mkdir(parents=True)
    (tree / "sub").mkdir()
    for name in ("a.py", "a.pyc", ".env", "sub/b.py", "sub/b.pyc", "__pycache__/c"):
        (tree / name).write_text(name)
    skip = shutil.ignore_patterns("*.pyc", "__pycache__")
    print(sorted(skip("x", ["a.pyc", "a.py", "__pycache__"])))
    print(shutil.copytree(str(tree), str(root / "one"), ignore=skip) == str(root / "one"), listing(root / "one"))
    shutil.copytree(str(tree), str(root / "two"), ignore=shutil.ignore_patterns("sub", ".*"))
    print(listing(root / "two"))
    shutil.copytree(str(tree), str(root / "one"), ignore=hidden, dirs_exist_ok=True)
    print(listing(root / "one"))
    shutil.copytree(str(tree / "sub"), str(root / "three"), copy_function=shutil.copy)
    print(listing(root / "three"))


def linked(root: Path) -> None:
    tree = root / "linked"
    tree.mkdir()
    (tree / "real").write_text("real")
    (tree / "link").symlink_to("real")
    shutil.copytree(str(tree), str(root / "followed"))
    shutil.copytree(str(tree), str(root / "kept"), symlinks=True)
    print((root / "followed" / "link").is_symlink(), (root / "kept" / "link").is_symlink())
    shutil.copy(str(tree / "link"), str(root / "copied"), follow_symlinks=False)
    print((root / "copied").is_symlink())
    (tree / "gone").symlink_to("nowhere")
    try:
        shutil.copytree(str(tree), str(root / "broken"))
    except shutil.Error as e:
        print("No such file or directory" in str(e), listing(root / "broken"))
    shutil.copytree(str(tree), str(root / "whole"), ignore_dangling_symlinks=True)
    print(listing(root / "whole"))


def removed(root: Path) -> None:
    plain = root / "plain"
    plain.write_text("plain")
    try:
        shutil.rmtree(str(plain))
    except NotADirectoryError:
        print("not a directory", plain.exists())
    shutil.rmtree(str(plain), ignore_errors=True)
    print(plain.exists())
    shutil.rmtree(str(root / "whole"))
    print((root / "whole").exists())


def main() -> None:
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        ignored(root)
        linked(root)
        removed(root)


if __name__ == "__main__":
    main()
