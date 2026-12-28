from collections.abc import Iterator


def lines(name: str) -> Iterator[str]:
    try:
        yield f"{name} 1"
        yield f"{name} 2"
    finally:
        print("close", name)


def read_again() -> None:
    it = lines("a")
    print(next(it))
    it.close()
    print(next(it, "ended"))


def closed_twice(early: bool) -> None:
    it = lines("b")
    print(next(it))
    if early:
        it.close()
    it.close()


def closed_in_a_loop() -> None:
    it = lines("c")
    for _ in range(2):
        it.close()


def closed_each_time() -> None:
    for name in ["d", "e"]:
        it = lines(name)
        print(next(it))
        it.close()
        print("next")


def main() -> None:
    read_again()
    closed_twice(True)
    closed_in_a_loop()
    closed_each_time()


if __name__ == "__main__":
    main()
