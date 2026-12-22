def main() -> None:
    parts = b"a,b,,c".split(b",")
    print(parts, b"-".join(parts), len(parts))
    print(b"  x y  ".split(), b" x y ".strip(), b"xxhixx".strip(b"x"), b"xxhixx".lstrip(b"x"), b"xxhixx".rstrip(b"x"))
    print(b"a b c".rsplit(), b"a,b,c".rsplit(b",", 1), b"a,b,c".split(b",", 1), b"a  b  c".split(None, 1))
    print(b"Hello \xc3\xa9".upper(), b"Hello \xc3\xa9".lower(), b"hello".replace(b"l", b"L"), b"abc".replace(b"", b"-"))
    print(b"hello".startswith(b"he"), b"hello".endswith(b"lo"), b"hello".find(b"l"), b"hello".find(b"z"))
    print(b"hello".count(b"l"), b"abc".count(b""), b"\xe9\xe9".count(b""), b"\xe9\xe9".replace(b"", b"."))
    print(b"\t a \n".strip(), b"\x0b\x0cb".strip(), b"".split(), b" ".split(), b"".split(b","))
    names = [b"b", b"a\x00", b"a", b""]
    print(sorted(names), names)
    names.sort()
    print(names, names.index(b"b"), names.count(b""), b"a" in names)
    seen: dict[bytes, int] = {}
    for w in [b"x", b"y", b"x", b"\x80\x81"]:
        seen[w] = seen.get(w, 0) + 1
    print(seen, len(seen), b"x" in seen)
    unique = {b"a", b"b"}
    unique.add(b"a")
    unique.add(b"c")
    print(len(unique), b"a" in unique, b"z" in unique)
    print([c for c in b"abc"], [bytes([c]) for c in b"abc"], {c for c in b"aab"} == {97, 98})


if __name__ == "__main__":
    main()
