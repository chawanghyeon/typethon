from dataclasses import dataclass


@dataclass
class Point:
    x: int
    y: int


def seen(p: Point) -> str:
    x = -1
    y = -1
    try:
        match p:
            case Point(x=0):
                return "origin line"
            case Point(x=x, y=y) if 10 // y > 1:
                return f"steep {x} {y}"
            case Point(x=x):
                return f"flat {x} {y}"
    except ZeroDivisionError as e:
        return f"{e}: {x} {y}"
    finally:
        print("left with", x, y)
    return "none"


def checked(text: str) -> bool:
    if text == "":
        raise ValueError("empty")
    return len(text) > 2


def first_case(words: list[str]) -> str:
    word = "none"
    for given in words:
        try:
            match given:
                case word if checked(word):
                    print("long", word)
                case _:
                    print("short", given)
        except ValueError as e:
            print("caught", e, f"[{word}]")
    return word


def in_a_union(v: int | str) -> str:
    n = 7
    try:
        match v:
            case str():
                return "text"
            case int(n) if 6 // n > 2:
                return f"small {n}"
            case int():
                return f"large {n}"
    except ZeroDivisionError:
        return f"zero {n}"


def main() -> None:
    for p in [Point(0, 5), Point(3, 4), Point(6, 9), Point(7, 0)]:
        print(seen(p))
    print(first_case(["long one", "ab", ""]))
    print(first_case(["", "abc"]))
    print(in_a_union(1), in_a_union(5), in_a_union(0), in_a_union("a"))


if __name__ == "__main__":
    main()
