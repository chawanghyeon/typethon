def show(name: str, count):
    if not name:
        return
    print(name + 1, count)


def join(x: str):
    y = x + 2
    print(y)


def give(x: str):
    y = x + 2
    print(y)
    return 3


def stop(x: str):
    raise ValueError(x + 2)


def main() -> None:
    show("a", 1)
    join("b")
    print(give("c"))
    stop("d")


if __name__ == "__main__":
    main()
