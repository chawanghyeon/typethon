class Table:
    def __init__(self) -> None:
        self.rows: dict[str, int] = {"a": 1}

    def __getitem__(self, key: str) -> int:
        return self.rows[key]


def main() -> None:
    t = Table()
    xs = [1, 2]
    for key in ("a", "b"):
        try:
            t[key]
            print("found")
        except KeyError as e:
            print("KeyError:", e)
    try:
        xs[5]
    except IndexError as e:
        print(e)
    d = {"x": [1]}
    try:
        d["y"]
    except KeyError as e:
        print(e)
    xs[0]
    len(xs) == 2
    1 / 3


if __name__ == "__main__":
    main()
