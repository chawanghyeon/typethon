def one_argument() -> None:
    d = {"a": 1}
    d.setdefault("a")


def types(d: dict[str, int]) -> None:
    e = {"a": 1}
    e.setdefault(1, 1)
    print(d, e)


def default_type() -> None:
    d = {"a": 1}
    d.setdefault("a", "b")


def readonly(d: dict[str, list[int]]) -> None:
    d.setdefault("a", []).append(1)


def not_a_dict(xs: list[int]) -> None:
    xs.setdefault(1, 1)


def moved_out() -> list[int]:
    d = {"a": [1]}
    return d.setdefault("a", [])


def held() -> None:
    d = {"a": [1]}
    bucket = d.setdefault("a", [])
    d.pop("a")
    bucket.append(1)


def moved_default() -> None:
    d = {"a": [1]}
    fresh = [2]
    d.setdefault("b", fresh)
    print(d, fresh)


def in_loop() -> None:
    d = {"a": 1}
    for k in d:
        d.setdefault(k + "x", 1)


def main() -> None:
    one_argument()
    types({})
    default_type()
    readonly({})
    not_a_dict([])
    moved_out()
    held()
    moved_default()
    in_loop()


if __name__ == "__main__":
    main()
