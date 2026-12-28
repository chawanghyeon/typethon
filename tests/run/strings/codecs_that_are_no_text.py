import tempfile


def encoded(text: str, name: str) -> str:
    try:
        return repr(text.encode(name))
    except LookupError as e:
        return f"LookupError {e}"


def decoded(data: bytes, name: str) -> str:
    try:
        return data.decode(name)
    except LookupError as e:
        return f"LookupError {e}"


def opened(path: str, name: str) -> str:
    try:
        with open(path, encoding=name) as f:
            return f.read()
    except LookupError as e:
        return f"LookupError {e}"


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = f"{folder}/text.txt"
        with open(path, "w") as f:
            f.write("abc")
        for name in ["hex", "Hex", "rot13", "rot-13", "base64", "zlib", "bz2_codec", "nope", "ascii"]:
            print(encoded("abc", name))
            print(decoded(b"abc", name))
            print(opened(path, name))


if __name__ == "__main__":
    main()
