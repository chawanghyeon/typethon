import os
import shutil
from pathlib import Path


class Store:
    def __init__(self, root: str | Path, spare: Path | str | None = None) -> None:
        self.root: Path = Path(root)
        self.spare: Path | str | None = spare
        self.raw: str | Path = root


def size(path: str | Path) -> int:
    with open(path) as f:
        return len(f.read())


def named(path: str | Path) -> str:
    path = Path(path)
    return path.name


def maybe(path: str | Path, deep: bool) -> str:
    if deep:
        path = Path(path)
        print(path.parent)
    return str(path)


def shown(path: str | Path | None) -> str:
    if path is None:
        return "none"
    return f"<{path}> {os.path.basename(path)}"


def main() -> None:
    p = Path("sp_one.txt")
    p.write_text("abc")
    print(size(p), size("sp_one.txt"), named("a/b"), named(Path("a//c")), maybe("a//b", True), maybe("a//b", False))
    s = Store("x//y", p)
    print(s.root, s.spare, s.raw, shown(p), shown("q/r"), shown(None))
    many: list[str | Path] = [p, "sp_one.txt"]
    print([size(m) for m in many])
    shutil.copy(p, "sp_two.txt")
    print(size("sp_two.txt"), os.path.exists(p))
    os.remove(p)
    os.remove("sp_two.txt")


if __name__ == "__main__":
    main()
