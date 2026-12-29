class Task:
    def __init__(self, n: int) -> None:
        self.n = n


def group(ns: list[int]) -> dict[str, list[Task]]:
    out: dict[str, list[Task]] = {}
    for n in ns:
        out.setdefault("even" if n % 2 == 0 else "odd", []).append(Task(n))
    return out


def main() -> None:
    for name, items in sorted(group([1, 2, 3]).items()):
        print(name, [t.n for t in items])


if __name__ == "__main__":
    main()
