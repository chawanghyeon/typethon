def make_source(n: int, seed: int) -> str:
    names = ["alpha", "beta", "gamma", "delta", "x", "y"]
    ops = ["+", "-", "*", "//", "%", "=="]
    lines: list[str] = []
    for _ in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        name = names[seed % len(names)]
        op = ops[seed // 7 % len(ops)]
        lines.append(f"{name}{seed % 13} {op} ({seed % 1000} + {name})")
    return "\n".join(lines)


def scan(src: str) -> dict[str, int]:
    counts = {"name": 0, "number": 0, "op": 0, "paren": 0}
    longest = ""
    i = 0
    n = len(src)
    while i < n:
        c = src[i]
        j = i + 1
        if c.isalpha():
            while j < n and src[j].isalnum():
                j += 1
            counts["name"] += 1
            word = src[i:j]
            if len(word) > len(longest):
                longest = word
        elif c.isdigit():
            while j < n and src[j].isdigit():
                j += 1
            counts["number"] += 1
        elif c in "()":
            counts["paren"] += 1
        elif not c.isspace():
            while j < n and src[j] in "/=":
                j += 1
            counts["op"] += 1
        i = j
    counts[longest] = len(longest)
    return counts


def main() -> None:
    n_lines = 2000
    counts = scan(make_source(n_lines, 7))
    keys = [k for k in counts]
    keys.sort()
    for k in keys:
        print(k, counts[k])


if __name__ == "__main__":
    main()
