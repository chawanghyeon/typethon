def readonly(d: dict[str, int]) -> None:
    d.update({"b": 2})


def other_type() -> None:
    d = {"a": 1}
    d.update({1: 1})


def count() -> None:
    d = {"a": 1}
    d.update()


def shared(rows: dict[str, list[int]]) -> None:
    d = {"a": [1]}
    d.update(rows)
    print(d)


def in_loop() -> None:
    d = {"a": 1}
    for k in d:
        d.update({k + "x": 1})


def main() -> None:
    readonly({})
    other_type()
    count()
    shared({})
    in_loop()


if __name__ == "__main__":
    main()
