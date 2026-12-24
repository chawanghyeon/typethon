class Bag:
    def __init__(self) -> None:
        self.items: list[str] = ["p", "q"]


def header_and_rest(lines: list[str]) -> str:
    it = iter(lines)
    head = next(it, "")
    return head + ":" + ",".join([line for line in it])


def main() -> None:
    xs = [1, 2, 3, 4]
    it = iter(xs)
    print(next(it), next(it))
    for x in it:
        print("rest", x)
    print(next(it, -1), next(it, None))
    try:
        print(next(it))
    except StopIteration:
        print("stopped")
    xs.append(5)
    print(xs)
    letters = iter("abc")
    print(next(letters), list(letters))
    ages = {"ann": 3, "bob": 4}
    names = iter(ages)
    print(next(names), next(names), next(names, "-"))
    entries = iter(ages.items())
    print(next(entries))
    for name, age in entries:
        print(name, age)
    n = 3
    numbers = iter(range(n))
    n = 0
    print(next(numbers), sum(numbers), n)
    made = iter([10, 20])
    print(next(made) + next(made))
    parts = iter("x y z".split())
    print(next(parts), list(parts))
    pairs = iter(zip([1, 2], ["a", "b"], strict=False))
    print(next(pairs), next(pairs), next(pairs, None))
    bag = Bag()
    held = iter(bag.items)
    print(next(held), next(held, "?"), next(held, "?"))
    print(header_and_rest(["h", "a", "b"]), header_and_rest([]))
    print([x for x in iter(xs)], list(iter({7})), sum(iter((1, 2))))


if __name__ == "__main__":
    main()
