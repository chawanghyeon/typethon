from typethon import inout


def clear(d: inout[dict[str, int]]) -> int:
    d.pop("b")
    return 10


def main() -> None:
    d = {"b": 2, "a": 1, "c": 3}
    d["a"] += clear(d)
    print(d)


if __name__ == "__main__":
    main()
