class Row:
    def __init__(self, name: str) -> None:
        self.name = name


class Table:
    def __init__(self) -> None:
        self.rows = [Row("a"), Row("b")]

    def find(self, name: str):
        for row in self.rows:
            if row.name == name:
                return row
        return None


def index(xs: list[int], x: int):
    for i in range(len(xs)):
        if xs[i] == x:
            return i
    return


def early(text: str):
    if text == "":
        return None
    if text.startswith("-"):
        return
    return text.upper()


def nothing(flag: bool):
    if flag:
        return
    print("ran")


def quiet(flag: bool) -> None:
    if flag:
        return None
    print("loud")


def silent(flag: bool):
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
