import io
import tarfile


def member(name: bytes, kind: bytes, body: bytes) -> bytes:
    size = f"{len(body):011o}".encode() + b"\x00"
    start = name.ljust(100, b"\x00") + b"0000644\x000000000\x000000000\x00" + size + b"00000000000\x00"
    rest = (kind + bytes(100) + b"ustar  \x00").ljust(356, b"\x00")
    checked = f"{sum(start + b'        ' + rest):06o}".encode() + b"\x00 "
    return start + checked + rest + body.ljust(512 * ((len(body) + 511) // 512), b"\x00")


def read(data: bytes) -> str:
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
            return str([(len(member.name), member.size) for member in tar.getmembers()])
    except tarfile.TarError as e:
        return f"{type(e).__name__} {e}"


def main() -> None:
    data = member(b"././@LongLink", b"L", b"n" * 150 + b"\x00") + member(b"n" * 100, b"0", b"ab") + bytes(1024)
    broken = data[:512] + b"\xff" + data[513:]
    print(read(data), read(data[:1024]), read(data[:1100]), read(data[:700]))
    print(read(broken[:1024]), read(broken[:1100]), read(broken[:1024] + b"x" * 512))


if __name__ == "__main__":
    main()
