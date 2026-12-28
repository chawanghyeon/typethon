import tinypkg

TEXT: str = "first" * 3
NAMES: tuple[str, ...] = ("ann", "bob")
ITEMS: list[str] = ["a", "b"]


def rename(text: str) -> str:
    global TEXT
    TEXT = text * 3
    return TEXT[:3]


def regroup(name: str) -> int:
    global NAMES
    NAMES = (name, name + "!", "new")
    return len(NAMES)


def replace_first(text: str) -> str:
    global ITEMS
    ITEMS[0] = text
    ITEMS.append(text)
    return "-".join(ITEMS)


def shown() -> None:
    print(TEXT, tinypkg.call_back("rename", "new"), len(TEXT))


def formatted() -> str:
    return f"{TEXT} {TEXT[:5]} {tinypkg.call_back('rename', 'other')} {TEXT[:5]}"


def added() -> str:
    global TEXT
    TEXT += str(tinypkg.call_back("rename", "last"))
    return TEXT


def added_often() -> str:
    global TEXT
    for part in ["x", "y", "z"]:
        TEXT += str(tinypkg.call_back("rename", part))
    return TEXT


def joined() -> str:
    return TEXT + str(tinypkg.call_back("rename", "sum")) + TEXT


def compared() -> bool:
    return TEXT == str(tinypkg.call_back("rename", TEXT[:1]))


def counted() -> int:
    return TEXT.count(str(tinypkg.call_back("rename", "cc")))


def displayed() -> list[str]:
    return [TEXT, str(tinypkg.call_back("rename", "list")), TEXT]


def beside(text: str) -> str:
    return f"{text} {tinypkg.call_back('rename', 'inner')} {text}"


def walked() -> None:
    for ch in TEXT:
        print(ch, tinypkg.call_back("rename", ch), TEXT)
    for name in NAMES:
        print(name, tinypkg.call_back("regroup", name), NAMES)


def grouped() -> None:
    for name in ["cid", "dan"]:
        print(NAMES, tinypkg.call_back("regroup", name), NAMES)
    print(ITEMS[0], tinypkg.call_back("replace_first", "z"), ITEMS)


def failed() -> None:
    global TEXT
    try:
        TEXT += str(tinypkg.call_back("rename", "lost")) + str(tinypkg.fail("own"))
    except tinypkg.TinyError:
        print("caught", TEXT)


def main() -> None:
    shown()
    print(formatted())
    print(added())
    print(added_often())
    print(joined(), TEXT)
    print(compared(), TEXT)
    print(counted(), TEXT)
    print(displayed(), TEXT)
    print(beside(TEXT), TEXT)
    walked()
    grouped()
    failed()
