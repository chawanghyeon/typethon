import io
import tarfile


def plain(name: str) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.size = 5
    return info


def main() -> None:
    buffer = io.BytesIO()
    try:
        with tarfile.open(fileobj=buffer, mode="w") as tar:
            tar.addfile(plain("a.txt"), io.BytesIO(b"hello"))
            raise ValueError("stopped")
    except ValueError as e:
        print(e, len(buffer.getvalue()))
    empty = io.BytesIO()
    try:
        with tarfile.open(fileobj=empty, mode="w") as bare:
            print(bare.getnames())
            raise ValueError("at once")
    except ValueError as e:
        print(e, len(empty.getvalue()))
    packed = io.BytesIO()
    try:
        with tarfile.open(fileobj=packed, mode="w:gz") as zipped:
            zipped.addfile(plain("b.txt"), io.BytesIO(b"hello"))
            raise ValueError("packed")
    except ValueError as e:
        print(e)
    packed.seek(0)
    with tarfile.open(fileobj=packed, mode="r:gz") as again:
        print(again.getnames())
    whole = io.BytesIO()
    for name in ("c.txt", "d.txt"):
        with tarfile.open(fileobj=whole, mode="w") as left:
            left.addfile(plain(name), io.BytesIO(b"hello"))
            break
    print(len(whole.getvalue()))


if __name__ == "__main__":
    main()
