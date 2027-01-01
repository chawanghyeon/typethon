from dataclasses import dataclass


@dataclass
class Item:
    name: str
    sizes: list[int]


def total(xs: list[int]) -> int:
    match xs:
        case []:
            return 0
        case [first, *rest]:
            return first + total(rest)


def ends(xs: list[str]) -> str:
    match xs:
        case [a, *_, b]:
            return f"{a}..{b}"
        case [a]:
            return a
        case []:
            return "-"


def middle(xs: tuple[int, ...]) -> list[int]:
    match xs:
        case (_, *mid, _):
            return mid
        case _:
            return []


def fixed(t: tuple[int, str, float]) -> str:
    match t:
        case (1, *rest):
            return f"one {rest}"
        case (n, _, f):
            return f"{n} {f}"


def kinds(x: list[int] | str | None) -> str:
    match x:
        case [1, *_] as whole:
            return f"starts with 1, {len(whole)}"
        case [n]:
            return f"only {n}"
        case "a" | None:
            return "a or none"
        case _:
            return "other"


def change(items: list[Item]) -> None:
    match items:
        case [Item(sizes=[a, *_]) as one, *_] if a > 1:
            print("big", one.name, a)
        case [one, *others]:
            print("first", one, len(others))
        case _:
            print("empty")


def command(line: str) -> str:
    match line.split():
        case ["go", ("north" | "south") as way]:
            return f"going {way}"
        case ["take", *things]:
            return f"taking {', '.join(things)}"
        case [word, *_]:
            return f"what is {word}?"
        case _:
            return "silence"


def main() -> None:
    print(total([1, 2, 3]), ends(["a", "b", "c"]), ends(["x"]), ends([]))
    print(middle((1, 2, 3, 4)), middle((1,)), fixed((1, "a", 2.5)), fixed((3, "b", 0.5)))
    print(kinds([1, 2]), kinds([4]), kinds("a"), kinds(None), kinds([]), kinds("zz"))
    change([Item("a", [5, 6]), Item("b", [])])
    change([Item("a", [0]), Item("b", [])])
    change([])
    print(command("go north"), command("take a b"), command("dance"), command(""))


if __name__ == "__main__":
    main()
