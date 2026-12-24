def make_lines(n: int, seed: int) -> list[str]:
    lines: list[str] = []
    for i in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        amount = seed % 1000000
        change = seed // 11 % 2001 - 1000
        price = amount / 100
        weight = 1 + amount / 7
        lines.append(f"{i:05d} {change:05d} {amount} {price:.2f} {weight}")
    return lines


def checksum(lines: list[str]) -> int:
    total = 0
    for i, line in enumerate(lines):
        total = (total * 31 + ord(line[i % len(line)])) % 1000000007
    return total


def main() -> None:
    n_lines = 20000
    lines = make_lines(n_lines, 42)
    text = "\n".join(lines)
    print(len(text), checksum(lines))
    print(lines[1])


if __name__ == "__main__":
    main()
