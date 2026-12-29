from pathlib import Path


def main() -> None:
    text = "aé世😀\u0085!"
    for codec in ["ascii", "latin-1", "cp1252", "utf-8", "utf-16"]:
        print(codec, text.encode(codec, "backslashreplace"))
    print(text.encode("ascii", errors="backslashreplace"), text.encode("cp1252", errors="backslashreplace"))
    raw = b"a\xff\xe4\xb8z\xf0\x9f\x98"
    print(raw.decode(errors="backslashreplace"), raw.decode("ascii", "backslashreplace"))
    print(b"\x81a\x9d".decode("cp1252", "backslashreplace"), b"a\x00\x00\xd8b".decode("utf-16-le", "backslashreplace"))
    p = Path("backslash.txt")
    p.write_bytes(raw + b"\n\xc3\xa9\xc3\n")
    for errors in ["backslashreplace", "replace"]:
        print(p.read_text(errors=errors), p.read_text("ascii", errors))
    with open(p, errors="backslashreplace") as f:
        for line in f:
            print(repr(line))
    with open(p, "w", encoding="ascii", errors="backslashreplace") as out:
        out.write(text)
    print(p.read_bytes(), bytearray(text, "ascii", "backslashreplace"))
    p.unlink()


if __name__ == "__main__":
    main()
