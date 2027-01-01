TABLE: dict[str, list[int]] = {"k": [1, 2]}


def f() -> None:
    global TABLE
    held = TABLE["k"]
    held.append(2)


def g() -> None:
    global TABLE
    for row in TABLE.values():
        row.append(1)


def h() -> None:
    global TABLE
    TABLE["k"].append(3)


def main() -> None:
    for n in TABLE["k"]:
        f()
        print(n)
    for n in TABLE["k"]:
        g()
        print(n)
    for n in TABLE["k"]:
        h()
        print(n)


if __name__ == "__main__":
    main()
