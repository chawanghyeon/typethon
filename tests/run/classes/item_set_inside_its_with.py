from typethon import inout


class Ledger:
    def __init__(self) -> None:
        self.data: dict[str, int] = {"a": 5, "b": 0}

    def __enter__(self: inout["Ledger"]) -> None:
        print("in")

    def __exit__(self: inout["Ledger"], kind: object, exc: object, tb: object) -> None:
        print("out", kind is None)

    def __getitem__(self, k: str) -> int:
        return self.data[k]

    def __setitem__(self: inout["Ledger"], k: str, v: int) -> None:
        self.data[k] = v


def move(r: inout[Ledger], n: int) -> None:
    with r:
        r["b"] = r["b"] + n
        r["a"] = r["a"] - n


def main() -> None:
    r = Ledger()
    move(r, 2)
    print(r.data)


if __name__ == "__main__":
    main()
