OPTIONS: dict[str, int] = {"width": 1, "height": 2}


def widen() -> int:
    global OPTIONS
    OPTIONS["width"] = 50
    OPTIONS["height"] += 1
    return 9


def noted(n: int) -> int:
    print("noted", n)
    return n


def area(width: int, height: int = 5, depth: int = 1) -> str:
    return f"{width} x {height} x {depth}"


def total(first: int, *rest: int, scale: int = 1) -> str:
    return f"{first} {rest} {scale}"


def label(text: str, size: int = 1, **more: int) -> str:
    return f"{text} {size} {more}"


def lengths(*rows: list[int], more: int) -> int:
    return sum(len(row) for row in rows) + more


def main() -> None:
    print(area(**OPTIONS, depth=widen()))
    print(area(**OPTIONS, depth=widen()))
    print(OPTIONS)
    print(total(noted(1), noted(2), noted(3), scale=noted(4)))
    print(total(1, *[noted(5), noted(6)], scale=noted(7)))
    print(label("a", depth=noted(8), size=noted(9)))
    print(label("b", **OPTIONS, size=noted(10)))
    print(total(0, OPTIONS["height"], scale=widen()))
    row = [1, 2]
    print(lengths(row, [3], more=len(row)))
    other = [1, 2]
    print(lengths(other, [noted(11)], more=len(other)))


if __name__ == "__main__":
    main()
