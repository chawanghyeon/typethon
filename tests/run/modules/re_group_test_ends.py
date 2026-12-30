import re

P = re.compile(r"(a)?(b)?(c)?")


def swapped(xs: list[str]) -> list[str]:
    out: list[str] = []
    m = P.match("a")
    for x in xs:
        if m is not None and m[1]:
            m = P.match(x)
            if m is not None:
                out.append(str(m[1]))
    return out


def tried(x: str) -> str:
    m = P.match("a")
    try:
        if m and m[1]:
            m = P.match(x)
            if x == "b":
                raise ValueError(x)
    except ValueError:
        return f"caught {m[1] if m else 0}"
    finally:
        print("last", m[1] if m else "")
    return str(m[1] if m else 0)


def walrus(x: str) -> str:
    m = P.match("a")
    if m and m[1] and (m := P.match(x)):
        return str(m[1])
    return "-"


def negated(x: str) -> str:
    m = P.match(x)
    assert m is not None
    if not (m[1] and m[2]):
        return f"{m[1]} {m[2]}"
    if m[3] is None or m[3] == "":
        return "no " + m[1] + m[2]
    return m[1] + m[2] + m[3]


def ored(x: str) -> str:
    m = P.match(x)
    assert m is not None
    if not m[1] or not m[2]:
        return repr((m[1], m[2]))
    return m[1] + m[2]


def looped(x: str) -> int:
    n = 0
    m = P.match(x)
    while m is not None and not m[3]:
        n += 1
        x += "c"
        if n > 3:
            break
        m = P.match(x)
    print(str(m[3]) if m else "none")
    return n


def matched(x: str) -> str:
    m = P.match(x)
    assert m
    match x:
        case "a" if m[1]:
            return m[1]
        case "b" if m[2] is not None:
            return m[2] + str(m[1])
        case _:
            return str(m[1]) + str(m[3])


def nested(x: str) -> list[str]:
    m = P.match(x)
    assert m

    def shown() -> str:
        return str(m[1] if m else 1)  # type: ignore

    out = [shown()]
    if m[1]:
        out.append(shown() + m[1])
        out += [m[1] + c for c in "xy"]

        def f(k: int) -> str:
            return str(m[1] if m else 0) * k  # type: ignore

        out.append(f(2))
    return out


def main() -> None:
    print(swapped(["b", "a"]), swapped(["a", "b", "c"]))
    print(tried("a"), tried("b"), tried("c"))
    print(walrus("a"), walrus("b"))
    print([negated(x) for x in ("a", "b", "ab", "abc", "")])
    print([ored(x) for x in ("a", "b", "ab", "")])
    print(looped("a"), looped("ab"), looped("d"), looped("abc"))
    print([matched(x) for x in ("a", "b", "c", "")])
    print(nested("a"), nested("b"))


if __name__ == "__main__":
    main()
