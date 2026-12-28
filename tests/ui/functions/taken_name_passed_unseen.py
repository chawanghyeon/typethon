from functools import partial


def total(start: int, list: list[int]) -> int:
    return start + len(list)


def shown(str: str) -> str:
    return str.upper()


class Box:
    def __init__(self, dict: dict[str, int]) -> None:
        self.held: int = len(dict)


class Crate(Box):
    def __init__(self) -> None:
        super().__init__(dict={"a": 1})


def main() -> None:
    from_ten = partial(total, 10)
    print(from_ten(list=[1, 2]))
    print(f"{shown(str='a')}")
    print(Crate().held)


if __name__ == "__main__":
    main()
