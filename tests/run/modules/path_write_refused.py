import tempfile
from pathlib import Path


def store(p: Path, text: str, name: str = "ascii") -> str:
    try:
        return str(p.write_text(text, encoding=name))
    except UnicodeEncodeError:
        return "not in the encoding"
    except LookupError as e:
        return str(e)
    except FileNotFoundError:
        return "no folder"


def main() -> None:
    with tempfile.TemporaryDirectory() as root:
        old, new = Path(root) / "old.txt", Path(root) / "new.txt"
        old.write_text("kept until now")
        print(store(old, "café"), repr(old.read_text()))
        print(store(new, "café"), new.exists())
        print(store(old, "cafe"), old.read_text(), store(old, "café", "latin-1"), old.read_bytes())
        print(store(old, "x", "no-such-encoding"), repr(old.read_text()))
        print(store(Path(root) / "missing" / "a.txt", "café"))


if __name__ == "__main__":
    main()
