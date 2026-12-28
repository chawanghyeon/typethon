import gzip
import io


def text(path: str, mode: str) -> str:
    with gzip.open(path, mode) as f:
        return f.read()


def save(path: str, data: bytes) -> None:
    with gzip.open(path, "wb") as f:
        f.write(data)


def latin(path: str) -> str:
    with gzip.open(path, "rt", encoding="latin-1") as f:
        return f.read()


def pack(data: bytes) -> bytes:
    buffer = io.BytesIO()
    with gzip.GzipFile(fileobj=buffer, mode="w") as f:
        f.write(data)
    return buffer.getvalue()


def main() -> None:
    save("a.gz", b"a")
    print(text("a.gz", "rt"), latin("a.gz"), pack(b"a"))


if __name__ == "__main__":
    main()
