import os
import shutil
import tempfile
from pathlib import Path


def commands(root: Path) -> None:
    tool = root / "tool"
    tool.write_text("#!/bin/sh\n")
    print(shutil.which("tool", path=str(root)))
    tool.chmod(0o755)
    print(shutil.which("tool", path=str(root)) == str(tool), shutil.which(str(tool)) == str(tool))
    print(shutil.which("tool", path=""), shutil.which("tool", mode=os.R_OK, path=f"/nowhere:{root}") == str(tool))


def owners(root: Path) -> None:
    path = str(root / "tool")
    shutil.chown(path, user=os.getuid())
    shutil.chown(path, group=(root / "tool").group())
    print((root / "tool").stat().st_uid == os.getuid())
    try:
        shutil.chown(path)  # type: ignore
    except ValueError as e:
        print(e)
    try:
        shutil.chown(path, "no_such_user_here")
    except LookupError as e:
        print(e)
    try:
        shutil.chown(path, group="no_such_group_here")
    except LookupError as e:
        print(e)


def sizes(root: Path) -> None:
    disk = shutil.disk_usage(str(root))
    print(disk.total > disk.used > 0, disk.free > 0, disk.total == disk[0])
    os.environ["COLUMNS"] = "100"
    os.environ["LINES"] = "30"
    size = shutil.get_terminal_size()
    print(size.columns, size.lines, size)


def main() -> None:
    with tempfile.TemporaryDirectory() as name:
        commands(Path(name))
        owners(Path(name))
        sizes(Path(name))


if __name__ == "__main__":
    main()
