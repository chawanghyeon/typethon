def rebound_after_handler() -> None:
    try:
        raise ValueError("first")
    except ValueError as e:
        print("caught", e)
    e = 5
    print(e + 1)


def bound_before_handler() -> None:
    err = "kept"
    print(err)
    try:
        raise KeyError("k")
    except KeyError as err:
        print("caught", err)
    err = "again"
    print(err)


def handlers_in_turn(words: list[str]) -> None:
    for word in words:
        try:
            print(word[0])
        except IndexError as e:
            print("index", e)
        try:
            print(int(word))
        except ValueError as e:
            print("value", e)


def generators_rebind() -> None:
    rows = [[1, 2], [3]]
    print([row for row in rows for row in row])
    print([x * y for x in range(3) for y in range(x)])
    names = ["ab", "c"]
    print([name for name in names for name in name])


def main() -> None:
    rebound_after_handler()
    bound_before_handler()
    handlers_in_turn(["a", ""])
    generators_rebind()


if __name__ == "__main__":
    main()
