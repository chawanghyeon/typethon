from typethon import inout


class Box:
    def __init__(self, n: int) -> None:
        self.n: int = n
        self.items: list[int] = [n] * n


def choose(kept: list[Box], out: inout[list[Box]], inner: bool, leave: bool, third: bool) -> str:
    cur = kept[0]
    seen = cur.n
    cur = Box(1)
    if inner:
        cur = Box(2)
        if leave:
            if third:
                cur = Box(3)
            out.append(cur)
            return f"left early after {seen}"
    out.append(cur)
    return f"at the end after {seen}"


def grown(kept: list[Box], out: inout[list[Box]], n: int) -> int:
    cur = kept[0]
    before = cur.n
    cur = Box(1)
    for _ in range(n):
        cur = Box(cur.n + len(cur.items))
    out.append(cur)
    return before


def read(n: int) -> dict[str, str]:
    return {"n": str(n)}


def rows(given: list[tuple[str, dict[str, str]]], inner: bool, leave: bool, third: bool) -> dict[str, dict[str, str]]:
    found: dict[str, dict[str, str]] = {}
    fields = read(1)
    if inner:
        fields = read(2)
        if leave:
            if third:
                fields = read(3)
            found["early"] = fields
            return found
    found["late"] = fields
    for pair in given:
        name, fields = pair
        print(name, fields.get("a"))
    return found


def main() -> None:
    kept = [Box(7)]
    out: list[Box] = []
    given = [("b", {"a": "1"}), ("c", {})]
    for inner in (False, True):
        for leave in (False, True):
            for third in (False, True):
                print(choose(kept, out, inner, leave, third))
                print(rows(given, inner, leave, third))
    for n in range(3):
        print(grown(kept, out, n))
    print([(box.n, len(box.items)) for box in out], kept[0].items)


if __name__ == "__main__":
    main()
