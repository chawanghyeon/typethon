def first(a: str) -> str:
    for name in ("x", "y"):
        value = a + name
        if value == "ay":
            print("hit", value)
    for value in ("p", a):
        if value != "":
            return value
    return "none"


def after(xs: list[str]) -> str:
    item = "start"
    for item in xs:
        print(item)
    return item


def inner(rows: list[list[int]]) -> int:
    total = 0
    for n in range(2):
        for row in rows:
            for n in row:  # noqa: PLW2901
                total += n
        total += n
    n = 100
    for n in rows[0]:
        total -= n
    n = 7
    n += 1
    return total + n


def words(text: str) -> list[str]:
    part = text.strip()
    print(part)
    out: list[str] = []
    for part in part.split(","):  # noqa: B020
        out.append(part.upper())
    part = "end"
    out.append(part)
    return out


def main() -> None:
    print(first("a"))
    print(after(["q", "r"]), after([]))
    print(inner([[1, 2], [3]]))
    print(words(" a,b "))


if __name__ == "__main__":
    main()
