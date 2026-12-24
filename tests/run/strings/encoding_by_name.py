import tempfile


def encoded(text: str, name: str) -> str:
    try:
        return repr(text.encode(name))
    except LookupError as e:
        return f"LookupError {e}"
    except UnicodeEncodeError as e:
        return f"UnicodeEncodeError {e}"


def decoded(data: bytes, name: str) -> str:
    try:
        return data.decode(name)
    except LookupError as e:
        return f"LookupError {e}"
    except UnicodeDecodeError as e:
        return f"UnicodeDecodeError {e}"


def saved(folder: str, name: str) -> str:
    path = f"{folder}/text.txt"
    try:
        with open(path, "w", encoding=name) as f:
            f.write("é\n")
        with open(path, encoding=name) as f:
            return f.read()
    except LookupError as e:
        return f"LookupError {e}"


def main() -> None:
    for name in ["utf-8", "UTF8", "utf_8", "latin-1", "ISO-8859-1", "L1", "ascii", "US-ASCII", "646", "nope", "no pe"]:
        print(name, encoded("aé", name), encoded("", name))
        print(name, decoded(b"a\xc3\xa9", name), decoded(b"", name) == "")
    kept = "ascii"
    print("é!".encode(kept, "replace"), "é!".encode(encoding=kept, errors="xmlcharrefreplace"))
    print(b"\xff!".decode(kept, errors="ignore"))
    with tempfile.TemporaryDirectory() as folder:
        for name in ["utf-8", "U8", "nope"]:
            print(name, saved(folder, name))
        try:
            with open(f"{folder}/missing", encoding="no" + kept) as f:
                print(f.read())
        except FileNotFoundError:
            print("missing")


if __name__ == "__main__":
    main()
