def shown(marks: dict[bool | None, str], values: list[int | None]) -> str:
    return "".join(marks[None if v is None else v > 0] for v in values)


def main() -> None:
    headers = [None, "a", "b"]
    headers += ["c"]
    print(headers, headers[0] is None)
    marks = {None: " ", True: "+", False: "-"}
    print(shown(marks, [None, 3, -1]), marks)
    print({1: None, 2: 3}, [None, 1.5], {"a": None, "b": [1]})
    print(len({None, 3}))
    print([None, (1, "x")], [[None, 1], [2, 3]])


if __name__ == "__main__":
    main()
