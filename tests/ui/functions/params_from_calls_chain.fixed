def scale(values: list[float], factor: int) -> list[float]:
    return [v * factor for v in values]


def report(values: list[float]) -> str:
    scaled = scale(values, 10)
    return f"{len(scaled)} values, last {scaled[-1]}"


def count_down(n: int) -> str:
    if n == 0:
        return "done"
    return count_down(n - 1)


def join_all(parts: list[str], sep: str) -> str:
    out = ""
    for part in parts:
        out += part + sep
    return out


def main() -> None:
    print(report([1.5, 2.5]))
    print(report([3.0]))
    print(count_down(3))
    names = ["ann", "bo"]
    print(join_all(names, ", "))
    print(names)


if __name__ == "__main__":
    main()
