import os
import tempfile
from pathlib import Path


def kinds(root: Path) -> None:
    real = root / "real.txt"
    real.write_text("one\ntwo\n", newline="\r\n")
    print(real.read_bytes())
    link, hard = root / "link.txt", root / "hard.txt"
    link.symlink_to(real)
    hard.hardlink_to(real)
    print(link.is_symlink(), link.readlink() == real, link.samefile(real), hard.samefile(real), hard.is_symlink())
    print(real.stat().st_nlink, real.stat().st_size, link.lstat().st_size == real.stat().st_size)
    print(real.is_socket(), real.is_fifo(), real.is_block_device(), real.is_char_device(), real.is_mount())
    print(Path("/dev/null").is_char_device(), Path("/").is_mount(), root.is_mount())
    broken = root / "broken"
    broken.symlink_to("nowhere")
    print(broken.exists(), broken.is_symlink(), broken.readlink())
    winding = root / "winding"
    winding.symlink_to("up/./down")
    print(winding.readlink())
    real.unlink()
    print(link.exists(), hard.read_text())


def owners(root: Path) -> None:
    made = root / "made.txt"
    made.touch(mode=0o600)
    print(made.owner() == root.owner(), len(made.group()) > 0, oct(made.stat().st_mode & 0o777))
    try:
        made.touch(exist_ok=False)
    except FileExistsError:
        print("exists")
    made.chmod(0o640)
    print(oct(made.stat().st_mode & 0o777))
    made.write_bytes(b"caf\xe9")
    print(made.read_text(encoding="utf-8", errors="replace") == "caf\ufffd", made.read_text(errors="ignore"))


def found(root: Path) -> None:
    (root / "pkg" / "sub").mkdir(parents=True)
    for name in ("pkg/a.py", "pkg/sub/b.py", "pkg/sub/c.txt"):
        (root / name).write_text(name)
    print(sorted(str(p.relative_to(root)) for p in root.glob("**/*.py")))
    print(sorted(str(p.relative_to(root)) for p in root.rglob("[bc].*")))
    print(sorted(p.name for p in (root / "pkg").iterdir()))


def main() -> None:
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        kinds(root)
        owners(root)
        found(root)
    print(Path("~").expanduser() == Path.home(), str(Path.cwd()) == os.getcwd())


if __name__ == "__main__":
    main()
