from typethon import inout

XS = [1, 2]
TABLE = {"x": [1]}


def drop(d: inout[dict[str, dict[str, list[int]]]]) -> str:
    del d["a"]
    return "x"


def dropped(d: inout[dict[str, dict[str, list[int]]]]) -> list[int]:
    del d["a"]
    return [0]


def swap_in() -> int:
    global XS
    XS = [9, 8]
    return 0


def retable() -> str:
    global TABLE
    TABLE = {"x": [2]}
    return "x"


def changed_by_key() -> None:
    d = {"a": {"x": [1, 2]}}
    found = d["a"].get(drop(d))
    print(found)


def changed_by_default() -> None:
    d = {"a": {"x": [1, 2]}}
    found = d["a"].get("x", dropped(d))
    print(found)


def rebound_by_index() -> None:
    print(XS[swap_in()])


def rebound_by_key() -> None:
    print(TABLE.get(retable()))


def main() -> None:
    changed_by_key()
    changed_by_default()
    rebound_by_index()
    rebound_by_key()


if __name__ == "__main__":
    main()
