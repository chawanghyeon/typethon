def main() -> None:
    raw: dict[str, int | None] = {"a": 1, "b": None}
    texts: dict[str, int | str | None] = {"a": 1, "b": None, "c": "x"}
    lists: dict[str, list[int] | None] = {"a": [1], "b": None}
    value = raw.get("a")
    other = raw.get("b")
    missing = raw.get("c")
    print(value, other, missing, value is None, other is None, missing is None)
    held = texts.get("c")
    if isinstance(held, str):
        print("str", held)
    print(texts.get("b"), texts.get("z"), raw.get("b", 5), raw.get("z", 5), raw.get("z", None))
    found = lists.get("a")
    if found is not None:
        print(len(found), found)
    print(lists.get("b") is None, lists.get("z") is None)
    popped = raw.pop("a", None)
    print(popped, raw)


if __name__ == "__main__":
    main()
