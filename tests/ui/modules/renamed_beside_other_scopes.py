int_ = 3


def first(n: int) -> str:
    str = f"first {n}"
    return str


def second(n: int) -> int:
    str_ = n + 1
    return str_


def third(n: int) -> str:
    str_ = n + 1
    str = f"third {str_}"
    return str


def fourth(n: int) -> int:
    len = n + 1

    def longer(more: int) -> int:
        return len + more

    return longer(2)


def fifth(n: int) -> int:
    len_ = 2
    int = n * len_
    return int + int_


def main() -> None:
    print(first(1), second(2), third(3), fourth(4), fifth(5))


if __name__ == "__main__":
    main()
