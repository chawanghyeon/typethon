import os
import tempfile
import zipfile
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

STAMP = (2024, 2, 29, 12, 34, 56)


def stamped(name: str, kind: int) -> ZipInfo:
    info = ZipInfo(name, date_time=STAMP)
    info.compress_type = kind
    return info


def build(path: str) -> None:
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as z:
        z.writestr(stamped("a.txt", ZIP_STORED), "alpha\nbeta\n")
        z.writestr(stamped("dir/b.txt", ZIP_DEFLATED), b"spam " * 2000)
        z.writestr(stamped("dir/caf\u00e9.txt", ZIP_DEFLATED), "\u00e9t\u00e9", compresslevel=9)
        z.writestr(stamped("\ud55c\uae00.txt", ZIP_STORED), "")
        noted = stamped("noted.bin", ZIP_STORED)
        noted.comment = b"a note"
        noted.external_attr = 0o755 << 16
        z.writestr(noted, bytes(range(256)))
        z.comment = b"the archive"
        print(z.mode, z.compression, z.filename == path)


def show(path: str) -> None:
    with zipfile.ZipFile(path) as z:
        print(z.mode, z.comment, len(z.infolist()), z.testzip())
        print(z.namelist())
        for info in z.infolist():
            print(info)
            print(info.filename, info.file_size, info.compress_size, info.CRC, info.date_time, info.is_dir())
            print(info.header_offset, info.flag_bits, info.create_version, info.extract_version, info.comment)
            print(len(z.read(info)))
        print(z.getinfo("a.txt").file_size, z.read("a.txt"))
        z.printdir()


def members(path: str) -> None:
    with ZipFile(path) as z:
        with z.open("a.txt") as f:
            print(f.name, f.mode, f.readable(), f.writable(), f.seekable())
            print(f.read(3), f.tell(), f.readline(), f.readline(2), f.read(), f.read())
            print(f.seek(2), f.read(2), f.seek(-3, 2), f.read(), f.seek(100), f.seek(-100, 1))
        with z.open("dir/b.txt") as f:
            print(f)
            print(f.seek(9995), f.read(), f.seek(0), f.read(4))
        print(f.closed)
        with z.open(z.getinfo("a.txt")) as g:
            for line in g:
                print(line)
        h = z.open("a.txt")
        print(h.readlines())
        h.close()


def files(folder: str) -> None:
    source = os.path.join(folder, "source.txt")
    with open(source, "w") as f:
        f.write("from a file\n" * 10)
    os.mkdir(os.path.join(folder, "empty"))
    path = os.path.join(folder, "files.zip")
    with ZipFile(path, "x") as z:
        z.write(source, "in/source.txt")
        z.write(source, arcname="packed.txt", compress_type=ZIP_DEFLATED, compresslevel=1)
        z.write(os.path.join(folder, "empty"), "empty")
        z.mkdir("made", 0o700)
    with ZipFile(path, "a") as z:
        z.writestr("later/last.txt", "last")
        print(z.read("later/last.txt"), z.read("packed.txt")[:11])
    with ZipFile(path) as z:
        print(z.namelist(), z.getinfo("made/"), z.getinfo("packed.txt").compress_size)
        out = os.path.join(folder, "out")
        z.extractall(out)
        print(sorted(os.listdir(out)), os.listdir(os.path.join(out, "later")))
        one = z.extract("in/source.txt", os.path.join(folder, "one"))
        print(os.path.relpath(one, folder), os.path.getsize(one))
        z.extractall(os.path.join(folder, "two"), members=["packed.txt"])
        print(os.listdir(os.path.join(folder, "two")))
    made = ZipInfo.from_file(source, "named.txt")
    print(made.filename, made.file_size, zipfile.is_zipfile(path), zipfile.is_zipfile(source))


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "made.zip")
        build(path)
        with open(path, "rb") as f:
            print(f.read().hex())
        show(path)
        members(path)
        files(folder)


if __name__ == "__main__":
    main()
