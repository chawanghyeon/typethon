import re


def main() -> None:
    b = re.compile(rb"(\w+)\s*=\s*(\w*)")
    for one in b.finditer(b"a=1  \xe9b = 22"):
        print(one[1], one[2], one.span(), one)
    print(b.sub(rb"<\2:\1>", b"a=1 b=2"), b.sub(lambda m: m[0].upper(), b"a=x"), re.split(rb"[,;]", b"a,b;c"))
    print(re.compile("a", re.I | re.M), re.compile(b"a", re.X), repr(re.I | re.M), str(re.X), re.NOFLAG, b.flags, re.compile("x").flags)
    print(re.findall(rb"(.?)", b"a\xc9s"), re.findall(rb"(?i)\xe9|k", b"\xc9K\xe9"), re.escape(b"a.b\xff"))


if __name__ == "__main__":
    main()
