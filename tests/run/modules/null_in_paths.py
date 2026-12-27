import glob
import os
import shutil
import tarfile
import tempfile
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

T = TypeVar("T")
BAD = "a\0b"
HERE = Path(BAD)


def tried(name: str, act: Callable[[], T]) -> None:
    try:
        act()
        print(name, "ran")
    except (OSError, TypeError, ValueError) as e:
        print(name, type(e).__name__, e)


def done(name: str, act: Callable[[], None]) -> None:
    try:
        act()
        print(name, "ran")
    except (OSError, TypeError, ValueError) as e:
        print(name, type(e).__name__, e)


def system() -> None:
    tried("listdir", lambda: os.listdir(BAD))
    done("mkdir", lambda: os.mkdir(BAD))
    done("makedirs", lambda: os.makedirs(BAD))
    done("makedirs deep", lambda: os.makedirs("x\0/y"))
    tried("stat", lambda: os.stat(BAD))
    tried("lstat", lambda: os.lstat(BAD))
    tried("open", lambda: os.open(BAD, 0))
    done("remove", lambda: os.remove(BAD))
    done("unlink", lambda: os.unlink(BAD))
    done("rmdir", lambda: os.rmdir(BAD))
    done("rename", lambda: os.rename(BAD, "b"))
    done("rename to", lambda: os.rename("b", BAD))
    done("replace", lambda: os.replace(BAD, "b"))
    done("replace to", lambda: os.replace("b", BAD))
    done("link", lambda: os.link(BAD, "b"))
    done("link to", lambda: os.link("b", BAD))
    done("symlink", lambda: os.symlink(BAD, "b"))
    done("symlink to", lambda: os.symlink("b", BAD))
    tried("readlink", lambda: os.readlink(BAD))
    done("chmod", lambda: os.chmod(BAD, 0o1))
    done("chown", lambda: os.chown(BAD, 1, 1))
    tried("access", lambda: os.access(BAD, 1))
    done("utime", lambda: os.utime(BAD))
    done("chdir", lambda: os.chdir(BAD))
    done("truncate", lambda: os.truncate(BAD, 1))
    tried("scandir", lambda: [e.name for e in os.scandir(BAD)])
    tried("walk", lambda: list(os.walk(BAD)))
    tried("realpath", lambda: os.path.realpath(BAD))
    tried("getsize", lambda: os.path.getsize(BAD))
    tried("getmtime", lambda: os.path.getmtime(BAD))
    tried("samefile", lambda: os.path.samefile(BAD, "b"))
    tried("samefile to", lambda: os.path.samefile(".", BAD))
    tried("exists", lambda: os.path.exists(BAD))
    tried("getenv", lambda: os.getenv(BAD))


def paths() -> None:
    tried("p.stat", lambda: HERE.stat())  # noqa: PLW0108
    tried("p.lstat", lambda: HERE.lstat())  # noqa: PLW0108
    done("p.mkdir", lambda: HERE.mkdir())  # noqa: PLW0108
    done("p.mkdir parents", lambda: HERE.mkdir(parents=True, exist_ok=True))
    done("p.rmdir", lambda: HERE.rmdir())  # noqa: PLW0108
    done("p.unlink", lambda: HERE.unlink())  # noqa: PLW0108
    done("p.unlink missing", lambda: HERE.unlink(missing_ok=True))
    tried("p.rename", lambda: HERE.rename("b"))
    tried("p.rename to", lambda: Path("b").rename(BAD))
    tried("p.replace", lambda: HERE.replace("b"))
    done("p.symlink_to", lambda: HERE.symlink_to("b"))
    done("p.symlink_to b", lambda: Path("b").symlink_to(BAD))
    done("p.hardlink_to", lambda: HERE.hardlink_to("b"))
    tried("p.readlink", lambda: HERE.readlink())  # noqa: PLW0108
    done("p.chmod", lambda: HERE.chmod(0o1))
    done("p.lchmod", lambda: HERE.lchmod(0o1))
    done("p.touch", lambda: HERE.touch())  # noqa: PLW0108
    done("p.touch new", lambda: HERE.touch(exist_ok=False))
    tried("p.read_text", lambda: HERE.read_text())  # noqa: PLW0108
    tried("p.read_bytes", lambda: HERE.read_bytes())  # noqa: PLW0108
    tried("p.write_text", lambda: HERE.write_text("x"))
    tried("p.write_bytes", lambda: HERE.write_bytes(b"x"))
    tried("p.iterdir", lambda: list(HERE.iterdir()))
    tried("p.glob", lambda: list(HERE.glob("*")))
    tried("p.rglob", lambda: list(HERE.rglob("*")))
    tried("p.resolve", lambda: HERE.resolve())  # noqa: PLW0108
    tried("p.resolve strict", lambda: HERE.resolve(strict=True))
    tried("p.samefile", lambda: HERE.samefile("b"))
    tried("p.owner", lambda: HERE.owner())  # noqa: PLW0108
    tried("p.group", lambda: HERE.group())  # noqa: PLW0108
    tried("p.is_dir", lambda: HERE.is_dir())  # noqa: PLW0108
    tried("p.is_symlink", lambda: HERE.is_symlink())  # noqa: PLW0108
    tried("glob", lambda: glob.glob("a\0b/*"))


def tools() -> None:
    tried("copyfile", lambda: shutil.copyfile(BAD, "b"))
    tried("copyfile to", lambda: shutil.copyfile("one", BAD))
    tried("copy", lambda: shutil.copy(BAD, "b"))
    tried("copy to", lambda: shutil.copy("one", BAD))
    tried("copy2", lambda: shutil.copy2(BAD, "b"))
    done("copymode", lambda: shutil.copymode(BAD, "b"))
    done("copymode to", lambda: shutil.copymode("one", BAD))
    done("copystat", lambda: shutil.copystat(BAD, "b"))
    done("copystat to", lambda: shutil.copystat("one", BAD))
    tried("copytree", lambda: shutil.copytree(BAD, "b"))
    tried("copytree to", lambda: shutil.copytree("full", BAD))
    tried("move", lambda: shutil.move(BAD, "b"))
    tried("move to", lambda: shutil.move("one", BAD))
    done("rmtree", lambda: shutil.rmtree(BAD))
    done("rmtree ignored", lambda: shutil.rmtree(BAD, ignore_errors=True))
    tried("disk_usage", lambda: shutil.disk_usage(BAD))
    tried("which", lambda: shutil.which(BAD))
    tried("make_archive", lambda: shutil.make_archive("b", "zip", BAD))
    done("unpack_archive", lambda: shutil.unpack_archive("a\0b.zip", "b"))
    tried("mkdtemp", lambda: tempfile.mkdtemp(prefix=BAD))
    tried("mkstemp", lambda: tempfile.mkstemp(prefix=BAD))
    tried("zip", lambda: zipfile.ZipFile(BAD))
    tried("is_zip", lambda: zipfile.is_zipfile(BAD))
    tried("tar", lambda: tarfile.open(BAD))


def main() -> None:
    with tempfile.TemporaryDirectory() as base:
        os.chdir(base)
        with open("one", "w") as f:
            f.write("x")
        os.mkdir("full")
        system()
        paths()
        tools()
        os.chdir("/")


if __name__ == "__main__":
    main()
