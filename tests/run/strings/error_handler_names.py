import tempfile
from pathlib import Path
from urllib.parse import unquote


def made(text: str, encoding: str, errors: str) -> str:
    try:
        return repr(bytearray(text, encoding, errors))
    except LookupError as e:
        return f"LookupError {e}"
    except UnicodeEncodeError as e:
        return f"UnicodeEncodeError {e}"


def read(p: Path, encoding: str | None, errors: str) -> str:
    try:
        return p.read_text(errors=errors) if encoding is None else p.read_text(encoding, errors)
    except LookupError as e:
        return f"LookupError {e}"


def written(p: Path, text: str, encoding: str, errors: str) -> str:
    try:
        return f"{p.write_text(text, encoding, errors)} {p.read_bytes()!r}"
    except LookupError as e:
        return f"LookupError {e}"
    except UnicodeEncodeError as e:
        return f"UnicodeEncodeError {e}"


def main() -> None:
    handlers = ["strict", "ignore", "replace", "xmlcharrefreplace", "surrogateescape", "surrogatepass", "no such"]
    with tempfile.TemporaryDirectory() as folder:
        p = Path(folder) / "text.txt"
        for errors in handlers:
            print(errors, made("abc", "ascii", errors), made("é!", "ascii", errors), made("é", "utf-8", errors))
            print(written(p, "abc", "ascii", errors), read(p, None, errors), read(p, "ascii", errors))
            print(written(p, "é!", "ascii", errors), unquote("a%62", "ascii", errors))
        for errors in ["backslashreplace", "namereplace"]:
            print(made("abc", "ascii", errors), written(p, "abc", "ascii", errors), read(p, None, errors))
        p.write_bytes(b"a\xff")
        for errors in ["ignore", "replace", "no such"]:
            print(read(p, None, errors), read(p, "ascii", errors), read(p, "latin-1", errors))


if __name__ == "__main__":
    main()
