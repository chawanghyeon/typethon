import io
import struct
import zipfile
import zlib


def archive(*members: tuple[str, bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in members:
            z.writestr(name, data)
    return out.getvalue()


def read_in_parts(data: bytes) -> None:
    with zipfile.ZipFile(io.BytesIO(data)) as z, z.open("a") as f:
        print(f.read(3), f.tell(), f.readline()[:5], f.tell(), len(f.read(5000)), f.tell())
        print(f.seek(100000), f.read(4), f.seek(-3, 2), f.read(), f.read(1), f.seek(1), f.read(4))
        print(f.seek(199990), len(f.readline()), len(f.read()), f.read(0))


def spoiled_later(data: bytes) -> None:
    start = data.index(b"PK\x01\x02")
    broken = data[: start - 200] + b"\xff" * 100 + data[start - 100 :]
    with zipfile.ZipFile(io.BytesIO(broken)) as z, z.open("a") as f:
        print(len(f.read(10)))
        try:
            print(len(f.read()))
        except (zipfile.BadZipFile, zlib.error) as e:
            print(type(e).__name__)


def claims_less(data: bytes) -> None:
    start = data.index(b"PK\x01\x02")
    small = data[: start + 24] + struct.pack("<L", 10) + data[start + 28 :]
    with zipfile.ZipFile(io.BytesIO(small)) as z:
        print(z.getinfo("a").file_size)
        try:
            print(z.read("a"))
        except zipfile.BadZipFile as e:
            print(e)


def longest_comment() -> None:
    out = io.BytesIO(archive(("a", b"x")))
    with zipfile.ZipFile(out, "a") as z:
        z.comment = b"c" * 65535
    for more in (b"", b"!", b"!!"):
        print(zipfile.is_zipfile(io.BytesIO(out.getvalue() + more)))


def main() -> None:
    data = archive(("a", b"abc\n" + bytes(range(256)) * 1000 + b"end"), ("b", b"b"))
    read_in_parts(data)
    lines = "".join(f"{i} {i * i * 7919 % 10007}\n" for i in range(20000)).encode()
    spoiled_later(archive(("a", lines)))
    claims_less(archive(("a", b"0123456789" * 100)))
    longest_comment()
    with zipfile.ZipFile(io.BytesIO(archive(("a", lines), ("empty", b"")))) as z, z.open("a") as f:
        print(sum(len(line) for line in f), z.read("empty"))


if __name__ == "__main__":
    main()
