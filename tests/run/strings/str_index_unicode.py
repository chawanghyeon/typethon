def picks(s: str, at: list[int]) -> str:
    out = ""
    for i in at:
        out += s[i]
    return out


def grown(n: int) -> str:
    s = "가"
    for k in range(n):
        s += "é" if k % 2 == 0 else "b"
        print(s[len(s) - 1], s[k // 2], len(s))
    return s


def middle(k: int) -> str:
    a = "ñü"
    b = "ab"
    w = a + b if k % 2 == 0 else b + a
    return w[2] + w[1]


def main() -> None:
    s = "héllo wörld ✓ 끝"
    t = "ǅemal ñ ü"
    print(picks(s, [0, 1, 2, 14, 13, 3, 12, -1, -2, 7, 0, 14]))
    print(picks(t, [8, 0, 7, 1, 6, 2]))
    mixed = ""
    for i in range(len(t)):
        mixed += s[i] + t[len(t) - 1 - i]
    print(mixed)
    print(s[3:9], s[9:3], s[-4:], s[:-12], s[5:6])
    g = grown(7)
    print(g, g[0], g[-1], g[3:6])
    for k in range(3):
        word = "é" * (k + 2) + str(k)
        print(word[-1], word[k], word[1 : k + 2])
    print(picks("aé" * 40, [79, 0, 40, 41, 1, 78, 39]))
    print([middle(k) for k in range(6)])


if __name__ == "__main__":
    main()
