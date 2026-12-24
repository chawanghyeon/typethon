import io
import os
import tempfile
import zipfile

STAMP = (2001, 1, 1, 0, 0, 0)


def packed(text: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr(zipfile.ZipInfo("a.txt", STAMP), text)
    return buffer.getvalue()


def opened(path: str, mode: str) -> None:
    try:
        with zipfile.ZipFile(path, mode) as z:  # type: ignore
            print(z.namelist())
    except zipfile.BadZipFile as e:
        print("BadZipFile", e)
    except FileExistsError:
        print("FileExistsError")
    except FileNotFoundError:
        print("FileNotFoundError")
    except ValueError as e:
        print("ValueError", e)


def damaged(data: bytes) -> None:
    buffer = io.BytesIO(data)
    with zipfile.ZipFile(buffer) as z:
        print(z.testzip())
        try:
            print(z.read("a.txt"))
        except zipfile.BadZipFile as e:
            print("BadZipFile", e)


def misused(path: str) -> None:
    z = zipfile.ZipFile(path, "w")
    z.writestr(zipfile.ZipInfo("a.txt", STAMP), "text")
    try:
        z.read("missing")
    except KeyError as e:
        print("KeyError", e)
    try:
        z.writestr(zipfile.ZipInfo("b.txt", STAMP), "text", compress_type=99)
    except NotImplementedError as e:
        print("NotImplementedError", e)
    z.close()
    z.close()
    print(z)
    try:
        z.writestr("c.txt", "text")
    except ValueError as e:
        print("ValueError", e)
    try:
        z.read("a.txt")
    except ValueError as e:
        print("ValueError", e)
    reading = zipfile.ZipFile(path)
    try:
        reading.writestr("c.txt", "text")
    except ValueError as e:
        print("ValueError", e)
    f = reading.open("a.txt")
    f.close()
    try:
        f.read()
    except ValueError as e:
        print("ValueError", e)
    reading.close()


def main() -> None:
    data = packed("some text")
    print(data.hex(), zipfile.is_zipfile(io.BytesIO(data)), zipfile.is_zipfile(io.BytesIO(b"no")))
    damaged(data)
    damaged(data.replace(b"some", b"same", 1))
    buffer = io.BytesIO(b"before" + data)
    with zipfile.ZipFile(buffer, "a") as z:
        z.writestr(zipfile.ZipInfo("b.txt", STAMP), b"more")
    with zipfile.ZipFile(buffer) as z:
        print(z.namelist(), z.read("a.txt"), z.read("b.txt"))
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "a.zip")
        opened(path, "r")
        opened(path, "q")
        opened(path, "x")
        opened(path, "x")
        opened(path, "r")
        with open(path, "wb") as f:
            f.write(b"not an archive")
        opened(path, "r")
        opened(path, "a")
        opened(path, "r")
        misused(path)
    try:
        zipfile.ZipInfo("old.txt", (1979, 12, 31, 0, 0, 0))
    except ValueError as e:
        print("ValueError", e)


if __name__ == "__main__":
    main()
