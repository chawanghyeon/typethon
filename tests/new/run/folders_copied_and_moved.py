import os
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar


def listing(root: Path) -> list[str]:
    return sorted([str(path.relative_to(root)) for path in root.rglob("*")])


T = TypeVar("T")


def told(act: Callable[[], T]) -> str:
    try:
        act()
    except OSError as error:
        return type(error).__name__
    return "fine"


def loud(src: str, dst: str) -> str:
    print("copies", os.path.basename(src))
    return shutil.copy(src, dst)


def files(root: Path) -> None:
    source = root / "source.txt"
    source.write_text("text")
    source.chmod(0o640)
    made: Path = shutil.copyfile(source, root / "plain.txt")
    print(made.name, made.read_text(), oct(made.stat().st_mode & 0o777) == "0o640")
    (root / "folder").mkdir()
    print(os.path.relpath(shutil.copy(source, root / "folder"), root))
    os.utime(source, (1000.25, 2000.5))
    kept = shutil.copy2(source, root / "kept.txt")
    print(os.stat(kept).st_mtime_ns == source.stat().st_mtime_ns, oct(os.stat(kept).st_mode & 0o777))
    print(told(lambda: shutil.copyfile(source, source)), told(lambda: shutil.copyfile(source, root / "no" / "x")))
    try:
        shutil.copyfile("same", "same")
    except FileNotFoundError as error:
        print(error)
    os.mkfifo(root / "pipe")
    print(told(lambda: shutil.copyfile(source, root / "pipe")))


def trees(root: Path) -> None:
    tree = root / "tree"
    (tree / "inner").mkdir(parents=True)
    for name in ("a.py", "a.pyc", "inner/b.py"):
        (tree / name).write_text(name)
    shutil.copytree(tree, root / "clean", ignore=shutil.ignore_patterns("*.pyc"), copy_function=shutil.copy)
    print(listing(root / "clean"))
    shutil.copytree(str(tree / "inner"), str(root / "told"), copy_function=loud)
    print(told(lambda: shutil.copytree(tree, root / "clean")))
    (tree / "lost").symlink_to("nowhere")
    try:
        shutil.copytree(tree, root / "broken")
    except shutil.Error as error:
        print(str(error).count("No such file"), listing(root / "broken"))
    print(shutil.move(str(tree), str(root / "moved")) == str(root / "moved"), tree.exists())
    print(told(lambda: shutil.move(root / "moved", root / "moved" / "inner")))
    shutil.move(root / "moved", root / "clean")
    print(listing(root / "clean"))
    shutil.rmtree(root / "clean")
    print((root / "clean").exists(), told(lambda: shutil.rmtree(root / "clean")))
    shutil.rmtree(root / "clean", ignore_errors=True)


def system(root: Path) -> None:
    tool = root / "tool"
    tool.write_text("#!/bin/sh\n")
    print(shutil.which("tool", path=str(root)))
    tool.chmod(0o755)
    print(shutil.which("tool", path=f"/nowhere:{root}") == str(tool), shutil.which("sh") is not None)
    usage = shutil.disk_usage(root)
    print(usage.total >= usage.used > 0, usage[2] > 0)
    try:
        shutil.chown(tool, "no_such_user_here")
    except LookupError as error:
        print(error)
    os.environ["COLUMNS"], os.environ["LINES"] = "100", "x"
    print(shutil.get_terminal_size((7, 9)).columns)


def main() -> None:
    with tempfile.TemporaryDirectory() as name:
        for part in (files, trees, system):
            part(Path(name))


if __name__ == "__main__":
    main()
