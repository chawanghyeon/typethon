from typing import Annotated, Literal, Optional, TypeAlias

Ident = int | str
Names = list[str]
Mode = Literal["r", "w"]
Pair: TypeAlias = tuple[int, str]
Maybe: TypeAlias = Optional[int]  # noqa: UP045


def show_id(x: Ident) -> str:
    if isinstance(x, int):
        return f"int {x}"
    return f"str {x}"


def first(xs: Names) -> str:
    return xs[0]


def swap(p: Pair) -> Pair:
    return (p[0] + 1, p[1] + "!")


def opened(mode: Mode, path: Annotated[str, "a path"]) -> str:
    return f"{mode}:{path}"


def count(xs: Annotated[list[int], "numbers"], limit: Annotated[int, 10] = 2) -> Annotated[int, "n"]:
    return len(xs) + limit


def twice(x: Maybe) -> int:
    if x is None:
        return 0
    return x * 2


def main() -> None:
    print(show_id(3), show_id("a"), first(["x", "y"]), swap((1, "a")))
    print(opened("r", "/tmp/x"), count([1, 2, 3]), count([1], 5), twice(4), twice(None))
    local: Annotated[Ident, "id"] = "z"
    print(local)


if __name__ == "__main__":
    main()
