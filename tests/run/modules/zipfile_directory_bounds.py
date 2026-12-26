import io
import os
import tempfile
import zipfile


def packed(names: list[str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for name in names:
            z.writestr(zipfile.ZipInfo(name, (2001, 1, 1, 0, 0, 0)), "text of " + name)
    return buffer.getvalue()


def from_memory(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return str([z.read(name) for name in z.namelist()])
    except (zipfile.BadZipFile, ValueError) as e:
        return f"{type(e).__name__} {e}"


def from_file(data: bytes, path: str) -> str:
    with open(path, "wb") as f:
        f.write(data)
    try:
        with zipfile.ZipFile(path) as z:
            return str([z.read(name) for name in z.namelist()])
    except (zipfile.BadZipFile, ValueError, OSError) as e:
        return f"{type(e).__name__} {e}"


def main() -> None:
    data = packed(["a.txt", "b.txt"])
    end = len(data) - 22
    changed = [data[20:], data[60:], b"front" + data]
    for at, value in ((12, 0), (12, 60), (12, 255), (16, 0), (16, 255), (10, 1), (10, 9)):
        changed.append(data[: end + at] + bytes([value]) + data[end + at + 1 :])
    with tempfile.TemporaryDirectory() as folder:
        for one in changed:
            print(from_memory(one))
            print(from_file(one, os.path.join(folder, "a.zip")))


if __name__ == "__main__":
    main()
