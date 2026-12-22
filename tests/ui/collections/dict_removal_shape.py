from typethon import inout


def clear_argument() -> None:
    d = {"a": 1}
    d.clear(1)


def popitem_argument() -> None:
    d = {"a": 1}
    d.popitem("a")


def pop_count() -> None:
    d = {"a": 1}
    d.pop("a", 1, 2)


def pop_default_type() -> None:
    d = {"a": 1}
    d.pop("a", "x")


def pop_key_type() -> None:
    d = {"a": 1}
    d.pop(1, None)


def pop_none_of_optionals(d: inout[dict[str, int | None]]) -> None:
    d.pop("a", None)


def in_loop() -> None:
    d = {"a": 1}
    for k in d:
        d.pop(k, None)


def keywords() -> None:
    d = {"a": 1}
    d.pop("a", default=1)
    d.clear(all=True)


def main() -> None:
    clear_argument()
    popitem_argument()
    pop_count()
    pop_default_type()
    pop_key_type()
    pop_none_of_optionals({})
    in_loop()
    keywords()


if __name__ == "__main__":
    main()
