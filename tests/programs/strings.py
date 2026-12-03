def shout(s: str) -> str:
    return s + "!"


def join(parts: list[str]) -> str:
    out = ""
    for p in parts:
        out += p
    return out


def main() -> None:
    a = "héllo"
    b = shout(a)
    print(a, b, len(a), len(b))
    print(a == "héllo", a != b, "abc" < "abd", "b" > "abc", "" < "a")
    words = ["it's", 'say "hi"', "tab\there", "line\nbreak", "back\\slash"]
    print(words)
    s = join(words)
    print(len(s))
    s += s
    print(len(s), str(42) + str(-7) + str(True) + str(2.5))
    t = "x"
    i = 0
    while i < 3:
        t = t + t
        i += 1
    print(t)


if __name__ == "__main__":
    main()
