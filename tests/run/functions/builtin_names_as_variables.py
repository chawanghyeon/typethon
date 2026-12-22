from dataclasses import dataclass


@dataclass
class Page:
    next: int
    input: str
    max: float


def pick(max: int, min: int, filter: str = "all", sorted: bool = False) -> str:
    return f"{max}-{min} {filter} {sorted}"


def total(input: list[int]) -> int:
    sum = 0
    for n in input:
        sum += n
    return sum


def main() -> None:
    page = Page(1, "text", 2.5)
    next = page.next + 1
    print(next, page.input, page.max, max(3, 4), sorted([2, 1]))
    print(pick(3, min=1), pick(1, 2, sorted=True), total([1, 2]))
    names = [str(all) for all in [1, 2]]
    print(names)


if __name__ == "__main__":
    main()
