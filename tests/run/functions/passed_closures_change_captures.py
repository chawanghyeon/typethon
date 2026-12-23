from collections.abc import Callable


def run(f: Callable[[], int]) -> int:
    return f()


def twice(f: Callable[[], int]) -> int:
    return run(f) + run(f)


def main() -> None:
    n = 0
    log: list[str] = []
    best: str | None = "best"
    words = ["ccc", "a", "bb"]

    def count() -> int:
        nonlocal n
        n += 1
        return n

    def note() -> int:
        log.append("noted")
        return len(log)

    if best is not None:
        print(run(count), twice(count))
        print(best)
    total = 10
    total += run(count)
    total += twice(note)
    first = words[0]
    print(run(count), first)
    words.sort(key=lambda w: len(w) + n)
    print(words, total, n, log)
    sizes = {"a": 1}
    sizes["a"] = run(count)
    sizes["b"] = twice(note)
    print(sizes)


if __name__ == "__main__":
    main()
