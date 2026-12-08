def parse(text: str) -> str:
    try:
        return str(float(text))
    except ValueError as e:
        return f"ValueError: {e}"


def main() -> None:
    best = float("inf")
    for x in [3.5, 1.25, 9.0]:
        if x < best:
            best = x
    print(best, float("-inf"), float("nan"), float(" -Infinity "), float("+NaN"))
    cases = ["1.5", "  -2e3\n", "1_000.25", ".5", "5.", "1e-7", "0.1", "\u0661\u0662.\u0665", "1e400", "-0.0", "3"]
    print([float(c) for c in cases])
    bad = ["", "abc", "1__0", "_1", "1_", "1_.5", "0x10", "1e", "nan(1)", "1.2.3", "infx", "1 2", "--1", "e5", "."]
    for b in bad:
        print(parse(b))


if __name__ == "__main__":
    main()
