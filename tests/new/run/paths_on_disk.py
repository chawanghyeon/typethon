import os
from pathlib import Path


def lines(path: Path) -> int:
    with path.open() as f:
        return len(f.readlines())


def main() -> None:
    top = Path("/tmp/typethon_paths_on_disk")
    (top / "a" / "b").mkdir(parents=True, exist_ok=True)
    (top / "a" / "one.py").write_text("x = 1\ny = 2\n")
    (top / "a" / "b" / "two.py").write_text("z\n", encoding="utf-8")
    (top / "three.txt").write_bytes(b"\x00\x01")
    print(lines(top / "a" / "one.py"), (top / "three.txt").read_bytes(), (top / "a/one.py").read_text())
    print(sorted(p.name for p in top.iterdir()), sorted(top.glob("*.txt")), sorted(top.rglob("*.py")))
    with (top / "three.txt").open("rb") as raw:
        print(raw.read(1))
    print(sorted(str(p.relative_to(top)) for p in top.glob("**/*")))
    print(next(top.glob("nothing"), None), next(top.glob("a/*.py"), None))
    moved = (top / "three.txt").rename(top / "four.txt")
    print(moved, moved.exists(), moved.is_file(), top.is_dir(), moved.stat().st_size)
    link = top / "link"
    link.symlink_to("four.txt")
    print(link.is_symlink(), link.readlink(), link.resolve().name, link.exists())
    link.unlink()
    link.unlink(missing_ok=True)
    try:
        link.unlink()
    except FileNotFoundError as e:
        print(e)
    for p in sorted(top.rglob("*"), reverse=True):
        if p.is_dir():
            p.rmdir()
        else:
            p.unlink()
    top.rmdir()
    print(top.exists(), Path.cwd() == Path(os.getcwd()), Path.home() == Path("~").expanduser(), Path("a").absolute() == Path.cwd() / "a")
    fresh = Path("/tmp/typethon_paths_touched")
    fresh.touch()
    print(fresh.owner() == Path("~").expanduser().owner(), os.path.getsize(fresh))
    os.remove(fresh)


if __name__ == "__main__":
    main()
