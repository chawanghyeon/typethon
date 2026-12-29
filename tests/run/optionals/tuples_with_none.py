STEPS = (("1000", "0"), ("3000", "0.10"), (None, "0.42"))
ROWS = [("a", 1), (None, 2)]


def main() -> None:
    for limit, rate in STEPS:
        print("rest" if limit is None else limit, rate)
    for name, n in ROWS:
        print(name or "-", n)
    local = [("a", 1), (None, 2)]
    for name, n in local:
        print(name, n)
    table = {"x": (1, None), "y": (2, "b")}
    print(table)
    print([(None, 1), ("z", 2)])


if __name__ == "__main__":
    main()
