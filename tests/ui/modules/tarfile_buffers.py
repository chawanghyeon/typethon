import io
import tarfile


def pack(mode: str) -> bytes:
    buffer = io.BytesIO()
    tar = tarfile.open(fileobj=buffer, mode="w:gz")
    tar.add("a.txt")
    tar.close()
    with tarfile.open(fileobj=buffer, mode=mode) as made:
        made.add("a.txt")
    return buffer.getvalue()


def early() -> None:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        tar.add("a.txt")
        print(len(buffer.getvalue()))
    held = tarfile.TarFile(fileobj=buffer)
    print(held.getnames())


def main() -> None:
    early()
    print(len(pack("w")))


if __name__ == "__main__":
    main()
