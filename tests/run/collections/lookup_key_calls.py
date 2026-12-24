from typethon import inout

XS = [5, 6, 7]
TABLE = {"a": [1], "b": [2]}
LOG: list[str] = []


def last() -> int:
    global LOG
    LOG.append("last")
    return len(XS) - 1


def named(keys: inout[list[str]]) -> str:
    global LOG
    LOG.append("named")
    return keys.pop()


def spare() -> list[int]:
    global LOG
    LOG.append("spare")
    return [0]


def add(n: int) -> int:
    global XS
    XS.append(n)
    return 0


def main() -> None:
    keys = ["c", "b", "a"]
    print(XS[last()])
    print(TABLE.get(named(keys)))
    print(TABLE.get(named(keys), [9]))
    print(TABLE.get(named(keys), spare()))
    nested = {"x": {"a": [3]}}
    print(nested["x"].get("a", spare()))
    print(XS[add(8)], XS)
    print(LOG)


if __name__ == "__main__":
    main()
