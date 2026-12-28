import codecs
import tempfile


def found(name: str) -> str:
    try:
        return codecs.lookup(name).name
    except ValueError as e:
        return f"ValueError {e}"
    except LookupError as e:
        return f"LookupError {e}"


def encoded(text: str, name: str) -> str:
    try:
        return repr(text.encode(name))
    except ValueError as e:
        return f"ValueError {e}"
    except LookupError as e:
        return f"LookupError {e}"


def decoded(data: bytes, name: str) -> str:
    try:
        return repr(data.decode(name))
    except ValueError as e:
        return f"ValueError {e}"
    except LookupError as e:
        return f"LookupError {e}"


def emptied(path: str, name: str) -> str:
    try:
        with open(path, "w", encoding=name) as f:
            f.write("new")
    except ValueError as e:
        return f"ValueError {e}"
    except LookupError as e:
        return f"LookupError {e}"
    return "written"


def main() -> None:
    for name in ["UTF 8", "utf-8", "utf\x008", "\x00ascii", "latin-1\x00", "no such"]:
        print(repr(name), found(name), encoded("a", name), encoded("", name), decoded(b"a", name))
    print(decoded(b"", "utf-8\x00x"), decoded(b"", "no such") == "''")
    with tempfile.TemporaryDirectory() as folder:
        path = f"{folder}/kept.txt"
        with open(path, "w") as f:
            f.write("before")
        for name in ["utf-8\x00", "no\x00such"]:
            print(emptied(path, name))
            with open(path) as f:
                print(f.read())
        print(emptied(path, "utf-8"))


if __name__ == "__main__":
    main()
