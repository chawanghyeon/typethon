def lengthened() -> None:
    s = "a"

    def longer() -> str:
        nonlocal s
        s += "b"
        return "c"

    s += longer()
    print(s)


def replaced() -> None:
    s = "a"

    def other() -> str:
        nonlocal s
        s = "z"
        return "c"

    s += other()
    print(s)


def renewed() -> None:
    xs = [1]

    def fresh() -> list[int]:
        nonlocal xs
        xs = [2]
        return [3]

    xs += fresh()
    print(xs)


def main() -> None:
    lengthened()
    replaced()
    renewed()


if __name__ == "__main__":
    main()
