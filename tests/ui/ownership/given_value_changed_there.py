def collect(n: int, found: list[int] | None = None) -> list[int]:
    if found is None:
        found = []
    for k in range(2, n):
        if n % k == 0:
            found.append(k)
    return found


def drained(queue: list[str]) -> list[str]:
    out: list[str] = []
    while queue:
        out.append(queue.pop())
    kept = [queue]
    return out + kept[0]


def joined(words: list[str]) -> str:
    kept = [words]
    return " ".join(kept[0])


def main() -> None:
    print(collect(12))
    seen = [1]
    print(len(collect(6, seen)))
    print(len(collect(15, seen)))
    print(seen)
    queue = ["a", "b"]
    print(drained(queue), queue)
    words = ["c", "d"]
    print(joined(words), words)


if __name__ == "__main__":
    main()
