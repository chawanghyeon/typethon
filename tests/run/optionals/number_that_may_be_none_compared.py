CALLS: list[str] = []


def rate(name: str) -> float | None:
    global CALLS
    CALLS.append(name)
    return None if name == "none" else float(len(name))


def share(part: float, whole: float | None) -> str:
    if whole == 0:
        return "no whole"
    return "unknown" if whole is None else f"{part / whole:.2f}"


def main() -> None:
    held: list[float | None] = [1.0, 0.0, None]
    for b in held:
        print(b == 0, b != 1, 0 == b, 1 != b, share(1.0, b))
    counts: list[int | None] = [1, 0, None, 2**53 + 1]
    for n in counts:
        print(n == 0.0, n != 1.0, n == 9007199254740992.0, n == True)  # noqa: E712
    print(rate("none") == 0, rate("abc") == 3, rate("none") != len(CALLS), CALLS)


if __name__ == "__main__":
    main()
