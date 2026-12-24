def total(xs: list[int] | None = None) -> int:
    if xs is None:
        xs = [1]
    return sum(xs)


def record(name: str, seen: list[str] | None = None) -> list[str]:
    if seen is None:
        seen = []
    seen.append(name)
    return seen


def note(name: str, seen: list[str] | None = None) -> int:
    seen = seen or []
    seen.append(name)
    return len(seen)


def main() -> None:
    k = [3, 4]
    print(total(), total(k), k)
    print(record("a"))
    print(record("b", ["x"]))
    print(note("b", ["x"]), note("c"))


if __name__ == "__main__":
    main()
