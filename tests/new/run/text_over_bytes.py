import io
import os
import tempfile


def main() -> None:
    with tempfile.TemporaryDirectory() as name:
        shown(os.path.join(name, "a.txt"))


def shown(path: str) -> None:
    raw = io.BytesIO("첫 줄\r\n둘\n셋".encode())
    text = io.TextIOWrapper(raw, encoding="utf-8")
    print(text.readline(), [line for line in text], raw.tell())
    out = io.BytesIO(b"0123")
    out.seek(6)
    out.write(b"ab")
    wrapped = io.TextIOWrapper(out, encoding="utf-8", newline="\r\n")
    wrapped.write("é\n")
    wrapped.flush()
    print(out.getvalue(), out.closed)
    with io.BytesIO(b"abc\ndef") as f:
        print(f.read(2), f.readlines(), f.seek(1), f.readline(1), f.truncate(), f.getvalue())
    print(f.closed)
    with open(path, "wb") as g:
        wrapped = io.TextIOWrapper(g, "utf-8")
        print("hé", file=wrapped)
        wrapped.flush()
    with open(path, "rb") as h:
        print(h.read())


if __name__ == "__main__":
    main()
