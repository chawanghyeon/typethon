from typethon import borrow


class Row:
    def __init__(self, name: str) -> None:
        self.name: str = name


class Table:
    def __init__(self) -> None:
        self.rows: list[Row] = [Row("a"), Row("b")]

    def find(self, name: str) -> borrow[Row | None]:
        for row in self.rows:
            if row.name == name:
                return row
        return None


def index(xs: list[int], x: int) -> int | None:
    for i in range(len(xs)):
        if xs[i] == x:
            return i
    return None


def early(text: str) -> str | None:
    if text == "":
        return None
    if text.startswith("-"):
        return None
    return text.upper()


def nothing(flag: bool) -> None:
    if flag:
        return
    print("ran")


def quiet(flag: bool) -> None:
    if flag:
        return None
    print("loud")


def silent(flag: bool) -> None:
    if flag:
        return None
    print("said")
    return None


def main() -> None:
    quiet(True)
    quiet(False)
    silent(True)
    silent(False)
    print(index([1, 2], 2), index([1], 5))
    print(early(""), early("-x"), early("ab"))
    nothing(True)
    nothing(False)
    table = Table()
    found = table.find("b")
    if found is not None:
        print(found.name)
    print(table.find("z") is None)


if __name__ == "__main__":
    main()
