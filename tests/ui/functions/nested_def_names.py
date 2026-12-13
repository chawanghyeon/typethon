def variable_and_function() -> None:
    total = 0

    def total(n: int) -> int:
        return n

    print(total)


def shadowed() -> None:
    total = 0

    def step(n: int) -> int:
        return n + total

    def wrap(total: int) -> int:
        return step(total)

    print(wrap(2))


def defined_twice() -> None:
    def step(n: int) -> int:
        return n

    def step(n: int) -> int:
        return n + 1

    print(step(1))


def main() -> None:
    variable_and_function()
    shadowed()
    defined_twice()


if __name__ == "__main__":
    main()
