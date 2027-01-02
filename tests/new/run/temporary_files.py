import os
import tempfile
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory


class Workspace:
    def __init__(self) -> None:
        self.held: TemporaryDirectory[str] = TemporaryDirectory(prefix="work-")
        self.root: Path = Path(self.held.name)


def left() -> str:
    space = Workspace()
    (space.root / "a" / "b").mkdir(parents=True)
    (space.root / "a" / "b" / "c.txt").write_text("c")
    print(space.root.is_dir(), space.root.name.startswith("work-"), repr(space.held) == f"<TemporaryDirectory {space.held.name!r}>")
    return space.held.name


def closed_in_folder(folder: str) -> None:
    for closes in (True, False):
        with TemporaryDirectory(dir=folder, ignore_cleanup_errors=closes) as top:
            (Path(top) / "locked").mkdir()
            (Path(top) / "locked" / "kept.txt").touch()
            os.symlink("/tmp", os.path.join(top, "link"))
            os.chmod(os.path.join(top, "locked"), 0o500)
        print(os.path.exists(top), os.path.exists("/tmp"))


def both_modes(folder: str) -> None:
    with NamedTemporaryFile(dir=Path(folder), suffix=".bin") as raw, NamedTemporaryFile("w+", dir=folder) as text:
        raw.write(b"\x00\x01")
        text.write("née\n")
        text.seek(0)
        raw.flush()
        print(Path(raw.name).read_bytes(), list(text), Path(text.name).stat().st_mode & 0o777, raw.mode)
    print(os.listdir(folder))


def removed_by_hand(folder: str) -> None:
    held = TemporaryDirectory(dir=folder)
    os.rmdir(held.name)
    held.cleanup()
    with NamedTemporaryFile("w", dir=folder, delete=False) as f:
        f.write("stays")
    print(open(f.name).read(), len(os.listdir(folder)))
    os.unlink(f.name)
    number, path = tempfile.mkstemp(".x", "y", folder)
    os.write(number, b"12")
    os.close(number)
    print(os.path.getsize(path), os.path.basename(path)[0], path[-2:])


def main() -> None:
    print(os.path.exists(left()), tempfile.gettempprefix(), os.path.isdir(tempfile.gettempdir()))
    with TemporaryDirectory() as folder:
        closed_in_folder(folder)
        both_modes(folder)
        removed_by_hand(folder)
        try:
            tempfile.mkdtemp(dir=os.path.join(folder, "none"))
        except FileNotFoundError as e:
            print(e.errno, str(e.filename).startswith(folder))
    print(os.path.exists(folder))
    with open("/tmp/typethon_modes", "w+b") as f:
        print(f.mode)
    with open("/tmp/typethon_modes", "r+b") as f, open("/tmp/typethon_modes", "ab") as g:
        print(f.mode, g.mode)
    os.unlink("/tmp/typethon_modes")


if __name__ == "__main__":
    main()
