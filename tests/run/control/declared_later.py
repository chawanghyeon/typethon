def label(n: int) -> str:
    text: str
    if n > 0:
        text = "pos"
    elif n < 0:
        text = "neg"
    else:
        text = "zero"
    return text


def build(n: int) -> list[str]:
    out: list[str]
    out = []
    for i in range(n):
        out.append(str(i))
    return out


def best(values: list[int]) -> int | None:
    found: int | None
    found = None
    for v in values:
        if found is None or v > found:
            found = v
    return found


def ratio(flag: bool) -> float:
    value: float
    if flag:
        value = 1.5
    else:
        value = 2.5
    return value


def main() -> None:
    print(label(1), label(-1), label(0))
    print(build(0), build(3))
    print(best([]), best([3, 9, 4]))
    print(ratio(True), ratio(False))


if __name__ == "__main__":
    main()
