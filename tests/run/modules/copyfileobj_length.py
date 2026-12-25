import shutil
import tempfile
from pathlib import Path

CHUNK = 16 * 1024


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        data = b"0123456789abcdef" * 3000
        (root / "a.bin").write_bytes(data)
        size = 1024
        with open(root / "a.bin", "rb") as source, open(root / "b.bin", "wb") as target:
            shutil.copyfileobj(source, target, length=CHUNK)
        with open(root / "a.bin", "rb") as source, open(root / "c.bin", "wb") as target:
            source.read(6)
            shutil.copyfileobj(source, target, size)
        with open(root / "a.bin", "rb") as source, open(root / "d.bin", "wb") as target:
            shutil.copyfileobj(fsrc=source, fdst=target, length=1024 * 1024)
        print((root / "b.bin").read_bytes() == data, (root / "c.bin").stat().st_size)
        print((root / "d.bin").read_bytes() == data)


if __name__ == "__main__":
    main()
