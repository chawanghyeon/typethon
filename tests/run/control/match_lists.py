from dataclasses import dataclass


@dataclass
class Item:
    name: str
    sizes: list[int]


def words(text: str) -> str:
    match text.split():
        case ["push", number]:
            return f"push {int(number)}"
        case ["load" | "store", index]:
            return f"slot {index}"
        case ["call", label, count] if count.isdigit():
            return f"call {label} {int(count) + 1}"
        case []:
            return "nothing"
        case [name]:
            return f"simple {name}"
        case _:
            return "other"


def held(items: list[Item]) -> int:
    match items:
        case [Item(name="a"), second]:
            return len(second.name)
        case [only]:
            return sum(only.sizes)
        case [Item(sizes=[1, n]), _, _]:
            return n
        case _:
            return -1


def maybe(xs: list[int] | None) -> str:
    match xs:
        case None:
            return "none"
        case [0, 0] | [1, 1]:
            return "same"
        case [a, b]:
            return f"{a + b}"
        case other:
            return f"{len(other)}"


def fixed(xs: tuple[int, ...], pair: tuple[str, list[int]]) -> str:
    match xs:
        case (1, x):
            left = f"one {x}"
        case (x, y, z):
            left = f"{x}{y}{z}"
        case _:
            left = "?"
    match pair:
        case ("k", [first]):
            return f"{left} {first}"
        case (name, rest):
            return f"{left} {name} {rest}"


def rows(xs: list[list[str]]) -> list[str]:
    out: list[str] = []
    for row in xs:
        match row:
            case [k, v]:
                out.append(f"{k}={v}")
            case [k]:
                out.append(k)
            case _:
                pass
    return out


def made(n: int) -> list[Item]:
    return [Item(f"i{k}", [k, k + 1]) for k in range(n)]


def main() -> None:
    for text in ("push 3", "load 1", "store 2", "call f 3", "call f x", "", "halt", "a b c d"):
        print(words(text))
    print(held([Item("a", []), Item("bcd", [])]), held([Item("x", [4, 5])]), held([]))
    print(held([Item("x", [1, 5]), Item("y", []), Item("z", [])]))
    print(maybe(None), maybe([0, 0]), maybe([1, 1]), maybe([1, 2]), maybe([]), maybe([1, 2, 3]))
    print(fixed((1, 5), ("k", [9])), fixed((1, 2, 3), ("k", [])), fixed((), ("z", [1])))
    print(rows([["a", "b"], ["c"], [], ["d", "e", "f"]]))
    match made(2):
        case [a, b]:
            print(a, b)
        case _:
            print("no")


if __name__ == "__main__":
    main()
