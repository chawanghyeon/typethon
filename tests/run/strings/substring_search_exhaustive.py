def word(bits: int, n: int) -> str:
    s = ""
    for i in range(n):
        s += "ab"[bits >> i & 1]
    return s


def mix(total: int, v: int) -> int:
    return (total * 31 + v + 7) % 1000000007


def main() -> None:
    total = 0
    for hn in range(10):
        for hb in range(1 << hn):
            h = word(hb, hn)
            for nn in range(1, 6):
                for nb in range(1 << nn):
                    sub = word(nb, nn)
                    total = mix(total, h.find(sub))
                    total = mix(total, h.count(sub))
                    total = mix(total, len(h.replace(sub, "c")))
                    total = mix(total, len(h.split(sub)))
                    total = mix(total, 1 if sub in h else 0)
        print(hn, total)
    seed = 12345
    for _ in range(3000):
        seed = (seed * 1103515245 + 12345) % 2147483648
        unit = word(seed >> 8, 1 + seed % 4).replace("b", "bc"[seed >> 20 & 1])
        sub = unit * (1 + (seed >> 4 & 3)) + word(seed >> 12, seed >> 16 & 3)
        h = unit * (seed >> 24 & 7) + sub * (seed >> 27 & 1) + unit * (seed >> 28 & 7) + sub[:-1]
        total = mix(total, h.find(sub))
        total = mix(total, h.count(sub))
        total = mix(total, len(h.replace(sub, "")))
        total = mix(total, len(h.split(sub)))
    print(total)


if __name__ == "__main__":
    main()
