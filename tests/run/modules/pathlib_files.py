import shutil
import tempfile
from pathlib import Path


def text_files(root: Path) -> None:
    notes = root / "notes.txt"
    print(notes.exists(), notes.is_file(), notes.is_dir())
    print(notes.write_text("one\ntwo\n"))
    print(notes.exists(), notes.is_file(), notes.is_dir(), root.is_dir())
    print(repr(notes.read_text()))
    print(notes.write_bytes(b"\x00\x01abc"))
    print(notes.read_bytes())
    with notes.open("w") as f:
        f.write("first\n")
        f.write("second\n")
    with notes.open() as f:
        print(f.readline().rstrip())
        print(f.readlines())
    with notes.open("a", encoding="utf-8") as f:
        f.write("third\n")
    print(notes.read_text(encoding="utf-8").splitlines())
    handle = notes.open()
    print(len(handle.read()))
    handle.close()


def directories(root: Path) -> None:
    deep = root / "x" / "y" / "z"
    try:
        deep.mkdir()
    except FileNotFoundError:
        print("no parent")
    deep.mkdir(parents=True)
    deep.mkdir(parents=True, exist_ok=True)
    try:
        deep.mkdir()
    except FileExistsError:
        print("exists")
    try:
        deep.mkdir(parents=True)
    except FileExistsError:
        print("exists again")
    print(deep.is_dir(), (root / "x").is_dir())
    try:
        (root / "x").rmdir()
    except OSError:
        print("not empty")
    deep.rmdir()
    (root / "x" / "y").rmdir()
    (root / "x").rmdir()
    print((root / "x").exists())


def listing(root: Path) -> None:
    for name in ["b.txt", "a.txt", "c.csv", ".dot.txt"]:
        (root / name).write_text(name)
    (root / "sub").mkdir()
    (root / "sub" / "deep.txt").write_text("d")
    (root / "sub" / "deeper").mkdir()
    (root / "sub" / "deeper" / "bottom.txt").write_text("b")
    print(sorted([q.name for q in root.iterdir()]))
    print(sorted([str(q.relative_to(root)) for q in root.glob("*.txt")]))
    print(sorted([str(q.relative_to(root)) for q in root.glob("[ab].txt")]))
    print(sorted([str(q.relative_to(root)) for q in root.glob("?.csv")]))
    print(sorted([str(q.relative_to(root)) for q in root.glob("s*/*.txt")]))
    print(sorted([str(q.relative_to(root)) for q in root.rglob("*.txt")]))
    print(sorted([str(q.relative_to(root)) for q in root.glob("**/*.txt")]))
    print(sorted([str(q.relative_to(root)) for q in root.glob("sub/*")]))
    print(len(list(root.glob("none*"))))
    print(len(list((root / "missing").glob("*"))))


def renames(root: Path) -> None:
    old = root / "old.txt"
    old.write_text("payload")
    new = old.rename(root / "new.txt")
    print(old.exists(), new.exists(), new.read_text(), new.name)
    again = new.replace(root / "again.txt")
    print(new.exists(), again.read_text())
    again.unlink()
    again.unlink(missing_ok=True)
    try:
        again.unlink()
    except FileNotFoundError:
        print("already gone")
    touched = root / "touched"
    touched.touch()
    print(touched.exists(), touched.read_text() == "")
    touched.touch()
    try:
        touched.touch(exist_ok=False)
    except FileExistsError:
        print("touch exists")


def resolving(root: Path) -> None:
    (root / "sub").mkdir(exist_ok=True)
    (root / "a.txt").write_text("a")
    p = root / "sub" / ".." / "a.txt"
    print(p.resolve() == (root / "a.txt").resolve(), p.resolve().is_absolute())
    print(Path("rel/x").absolute() == Path.cwd() / "rel" / "x")
    print(Path.cwd().is_dir(), Path.home().is_absolute(), Path("~").expanduser() == Path.home())
    print((root / "nothing" / "here").resolve().name)
    try:
        (root / "nothing").resolve(strict=True)
    except FileNotFoundError:
        print("strict")


def errors() -> None:
    gone = Path("/typethon_no_such_dir")
    for action in range(5):
        try:
            if action == 0:
                gone.joinpath("x.txt").read_text()
            elif action == 1:
                (gone / "a" / "b").mkdir()
            elif action == 2:
                (gone / "f").unlink()
            elif action == 3:
                gone.rmdir()
            else:
                gone.joinpath("x.txt").write_text("x")
        except OSError as e:
            print(e)


def main() -> None:
    root = Path(tempfile.mkdtemp())
    try:
        text_files(root)
        directories(root)
        listing(root)
        renames(root)
        resolving(root)
        errors()
    finally:
        shutil.rmtree(root)
    print(root.exists())


if __name__ == "__main__":
    main()
