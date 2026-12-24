from typethon import inout


def log(template: str, *args: int) -> str:
    return template % args


def joined(template: str, *args: str, **names: int) -> str:
    return template.format(*args, **names)


def tried(template: str, xs: list[int]) -> str:
    try:
        return template.format(*xs)
    except IndexError as e:
        return str(e)


def note(seen: inout[list[str]], name: str) -> str:
    seen.append(name)
    return name


def main() -> None:
    print(log("%d-%03d", 1, 2), log("none"))
    try:
        print(log("%d", 1, 2))
    except TypeError as e:
        print(e)
    try:
        print(log("%d %d", 1))
    except TypeError as e:
        print(e)
    print(joined("{0}{1}{n:>3}{m}", "a", "b", n=1, m=2))
    try:
        print(joined("{} {n}", "a", m=2))
    except KeyError as e:
        print("missing", e)
    print(tried("{} {}", [4, 5, 6]), tried("{3}", [4, 5, 6]))
    pair = ("x", 2.5)
    template = "%s=%.2f"
    print(template % pair)
    named = "{1:.1f} {0}"
    print(named.format(*pair))
    row = {"id": 7, "size": 12}
    keyed = "%(id)04d %(size)s %(id)x %%"
    print(keyed % row)
    whole = "%s"
    print(whole % row, whole % {"a": 1, "b": "t"}, whole % [1, 2])
    shape = "%(name)s is %(age)d and %(name)r"
    print(shape % {"name": "Ada", "age": 36})
    print("{id}/{size}".join(["<", ">"]).format_map(row))
    seen: list[str] = []
    order = "{1}{0}"
    print(order.format(note(seen, "a"), note(seen, "b")), seen)


if __name__ == "__main__":
    main()
