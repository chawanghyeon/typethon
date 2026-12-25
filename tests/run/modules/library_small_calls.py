import platform
import shutil
import socket
import tempfile
from pathlib import Path


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        source, target = Path(folder) / "a.txt", Path(folder) / "b.txt"
        source.write_text("one\ntwo\n")
        with open(source, "rb") as f, open(target, "wb") as g:
            f.readline()
            shutil.copyfileobj(f, g)
        print(target.read_text())
    print(socket.gethostname() == platform.node())


if __name__ == "__main__":
    main()
