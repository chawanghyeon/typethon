import tempfile
from pathlib import Path


def load(p: Path, encoding: str | None = None) -> str:
    return p.read_text(encoding=encoding)


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        p = Path(folder) / "a.txt"
        print(p.write_text("é\n", encoding="utf-8"), p.read_text(encoding="UTF-8"), p.read_text("utf8"))
        print(p.write_text("é\n", "latin-1"), p.read_bytes(), p.read_text("latin-1"), load(p, "cp1252"))
        print(p.write_text("é€\n", encoding="utf-8-sig", newline="\r\n"), p.read_bytes(), load(p, "utf-8-sig"))
        print(p.write_text("é€\n", encoding="ascii", errors="replace"), load(p), p.read_text(None, "strict"))
        for name in ["ascii", "nope", "utf-16"]:
            try:
                p.write_text("é", encoding=name)
                print(p.read_bytes(), p.read_text(encoding=name))
            except (UnicodeEncodeError, LookupError) as e:
                print(type(e).__name__, e)


if __name__ == "__main__":
    main()
