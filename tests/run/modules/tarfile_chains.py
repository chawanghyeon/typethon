import gzip
import io
import tarfile


def header(name: str, kind: bytes, size: int) -> bytes:
    made = bytearray(512)
    made[0:100] = name.encode().ljust(100, b"\0")
    made[100:108] = b"0000644\0"
    made[108:116] = b"0000000\0"
    made[116:124] = b"0000000\0"
    made[124:136] = f"{size:011o}\0".encode()
    made[136:148] = b"00000000000\0"
    made[148:156] = b" " * 8
    made[156:157] = kind
    made[257:265] = b"ustar  \0"
    made[148:156] = f"{sum(made):06o}\0 ".encode()
    return bytes(made)


def tried(data: bytes) -> None:
    try:
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            print(tar.getnames())
    except (tarfile.TarError, RecursionError) as e:
        print(type(e).__name__)


def main() -> None:
    last = header("last", b"0", 0) + bytes(1024)
    long = header("././@LongLink", b"L", 6) + b"a/b/c".ljust(512, b"\0")
    tried(long + last)
    tried(long * 50 + last)
    tried(long * 5000 + last)
    tried(header("x", b"x", 0) * 5000 + last)
    whole = header("one", b"0", 3) + b"one".ljust(512, b"\0") + last
    parts = b"".join([gzip.compress(whole[i : i + 100], mtime=0) for i in range(0, len(whole), 100)])
    print(tarfile.is_tarfile(io.BytesIO(parts)), tarfile.is_tarfile(io.BytesIO(parts[:200])))
    tried(parts)
    tried(parts + bytes(100))
    many = b"".join([gzip.compress(whole[i : i + 1], mtime=0) for i in range(len(whole))]) + gzip.compress(b"") * 100000
    tried(many)


if __name__ == "__main__":
    main()
