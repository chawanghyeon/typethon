def check(at: int) -> None:
    if at > 0:
        raise ValueError(f"no {at}")


class Box:
    def __init__(self, name: str | None, at: int) -> None:
        self.name: str | None = name
        check(at)
        rows = ["".join(["row", str(at)])]
        if at == 0:
            self.rows: list[str] = rows
        else:
            self.rows = [*rows, "more"]
        check(at + 1)
        self.last: str = self.rows[0]
        check(at + 2)

    def __del__(self) -> None:
        pass


ENDED: list[str] = []


class Kept:
    def __init__(self, text: str) -> None:
        self.text: str = text

    def __del__(self) -> None:
        global ENDED
        ENDED.append(self.text)


class Pair:
    def __init__(self, first: str, at: int) -> None:
        self.first: Kept = Kept(first + "1")
        check(at)
        self.second: Kept = Kept(first + "2")
        check(at + 1)


def main() -> None:
    for at in range(-3, 2):
        try:
            box = Box("".join(["a", str(at)]), at)
            print(box.name, box.rows, box.last)
        except ValueError as e:
            print(e)
    for at in range(-1, 2):
        try:
            pair = Pair("p", at)
            print(pair.first.text, pair.second.text)
        except ValueError as e:
            print(e)
    print(sorted(ENDED))


if __name__ == "__main__":
    main()
