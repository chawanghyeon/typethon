from collections.abc import Iterator


def shout(text: str) -> str:
    print("shout", text)
    return text.upper()


def numbers(limit: int) -> Iterator[int]:
    for i in range(limit):
        print("give", i)
        yield i


def mapped(text: str) -> None:
    for part in filter(None, (p.strip() for p in text.split(","))):
        print(part)
    for part in map(str.upper, (p.strip() for p in text.split(","))):
        print(part)
    print(list(filter(None, (p.strip() for p in text.split(",")))))
    print(list(map(len, (p.strip() for p in text.split(",") if p))))
    print(sum(map(len, (p for p in text.split(",")))), [x for x in filter(None, (p for p in text.split(",")))])
    print(",".join(filter(None, (p.strip() for p in text.split(",")))))
    for pair in map(lambda s: s * 2, (a + b for a in "xy" for b in "12")):
        print(pair)


def counted(text: str) -> None:
    for i, part in enumerate(p.strip() for p in text.split(",")):
        print(i, part)
    for i, (key, value) in enumerate((p, len(p)) for p in text.split(",") if p):
        if value > 1:
            continue
        print(i, key, value)
    for i, x in enumerate((a + b for a in "xy" for b in "12"), start=1):
        if i == 3:
            break
        print(i, x)
    else:
        print("never")
    print(list(enumerate(p.strip() for p in text.split(","))))
    print({i: p for i, p in enumerate((shout(p) for p in "ab"), 5) if p != "A"})


def paired(names: list[str]) -> None:
    for a, b in zip((p for p in "ab"), (q for q in "cd"), strict=True):
        print(a, b)
    for name, n in zip(names, (n * 2 for n in numbers(9)), strict=False):
        print(name, n)
    for mark, name in zip((shout(p) for p in "abc"), names, strict=False):
        print(mark, name)
    print(dict(zip(names, (shout(n) for n in names), strict=False)))
    print(list(zip(names, (len(n) for n in names), strict=False)))
    print([a * n for a, n in zip(names, (n for n in numbers(3)), strict=False) if n])


def main() -> None:
    mapped("a, b,, c")
    counted("a, b,, c")
    paired(["one", "two"])


if __name__ == "__main__":
    main()
