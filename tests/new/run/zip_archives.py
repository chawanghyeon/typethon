import io
import os
import tempfile
import zipfile
import zlib


def tried(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return repr([(i.filename, z.read(i)) for i in z.infolist()])
    except (zipfile.BadZipFile, EOFError, NotImplementedError, RuntimeError, zlib.error, ValueError) as e:
        return f"{type(e).__name__} {e}"


def main() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        info = zipfile.ZipInfo("가나.txt", (2024, 5, 6, 7, 8, 10))
        info.comment = b"note"
        info.external_attr = 0o644 << 16
        z.writestr(info, "내용")
        print(info, info.CRC, info.header_offset, info.file_size)
        packed = zipfile.ZipInfo("é.txt", (2001, 2, 3, 4, 5, 6))
        packed.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(packed, b"abc" * 1000)
        with z.open(zipfile.ZipInfo("big", (1999, 12, 31, 23, 59, 58)), "w") as f:
            for n in range(300):
                f.write(f"{n}\n".encode())
            try:
                z.read("big")
            except (KeyError, ValueError) as e:
                print(e)
        z.mkdir("dir")
        z.comment = b"whole"
        print(z.namelist(), z.getinfo("dir/").is_dir())
    data = buffer.getvalue()
    print(len(data), zlib.crc32(data), zipfile.is_zipfile(buffer), zipfile.is_zipfile(io.BytesIO(b"abc")))
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        print(z.comment, z.testzip(), z.infolist())
        z.printdir()
        with z.open("é.txt") as f:
            print(f.read(5), f.seek(2990), f.read(), f.seek(1), f.readline(4), f.tell(), f.seek(-3, 2), f.read(), f.seekable())
        with z.open("big") as f:
            print(f.readline(), f.seek(40), f.read(3), f.seek(0), len(f.readlines()))
        text = io.TextIOWrapper(z.open("big"), "utf-8")
        print(sum([int(line) for line in text]))
        try:
            z.read("none")
        except KeyError as e:
            print(e)
    for at in range(0, len(data), 7):
        bad = data[:at] + bytes([data[at] ^ 0x21]) + data[at + 1 :]
        print(at, tried(bad)[:160])
    for at in range(0, len(data), 41):
        print(at, tried(data[:at])[:80])
    print(tried(b"head" + data)[:200])
    with tempfile.TemporaryDirectory() as name:
        path = os.path.join(name, "a.zip")
        os.makedirs(os.path.join(name, "in/sub"))
        with open(os.path.join(name, "in/sub/x.txt"), "w") as out:
            out.write("x" * 100)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            z.write(os.path.join(name, "in/sub/x.txt"), "sub/x.txt")
            z.write(os.path.join(name, "in"), "folder")
            z.writestr("../up.txt", "up")
        with zipfile.ZipFile(path, "a") as z:
            z.writestr("late.txt", b"late")
            print(z.read("late.txt"), z.mode)
        with zipfile.ZipFile(path) as z:
            print([(i.filename, i.file_size, i.compress_size, i.compress_type) for i in z.infolist()])
            z.extractall(os.path.join(name, "out"))
            print(z.extract("late.txt", name) == os.path.join(name, "late.txt"))
        for root, folders, files in os.walk(os.path.join(name, "out")):
            folders.sort()
            print(root[len(name) :], sorted(files))
        try:
            z.read("late.txt")
        except ValueError as e:
            print(e)


if __name__ == "__main__":
    main()
