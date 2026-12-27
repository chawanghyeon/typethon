import os
import shutil
import tempfile
from pathlib import Path


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        source, target = str(Path(folder) / "a.txt"), str(Path(folder) / "b.txt")
        Path(source).write_text("text")
        os.utime(source, (1000.25, 2000.5))
        shutil.copy2(source, target)
        before, after = os.stat(source), os.stat(target)
        print(before.st_mtime_ns == after.st_mtime_ns, before.st_mtime_ns % 1000000000 != 0)
        Path(target).touch()
        print(os.stat(target).st_mtime_ns > before.st_mtime_ns)


if __name__ == "__main__":
    main()
