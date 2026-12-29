def f(xs: list[int], t: str) -> None:
    match xs:
        case [a, b]:
            print(a, b)
    match xs:
        case [a, b]:
            print(a, b)
        case [1, 2]:
            print("never")
        case ["x", _]:
            print("never")
        case _:
            print("rest")
    match xs:
        case [a, _]:
            xs.append(a)
        case _:
            pass
    match t:
        case [a, b]:
            print(a, b)
        case _:
            pass


if __name__ == "__main__":
    f([1, 2], "ab")
