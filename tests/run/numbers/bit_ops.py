def main() -> None:
    inf = 1 << 60
    print(inf, inf >> 58, 5 & 3, 5 | 3, 5 ^ 3, ~5, -9 >> 1, -1 << 3, 1 >> 70, -1 >> 70)
    mask = 0
    for bit in range(0, 8, 3):
        mask |= 1 << bit
    mask ^= 1
    mask &= ~8
    mask <<= 2
    mask >>= 1
    print(mask, True & False, True | False, True ^ True)


if __name__ == "__main__":
    main()
