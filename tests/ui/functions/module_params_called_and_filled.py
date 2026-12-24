def kept(lines, wanted) -> list[str]:
    return [line for line in lines if wanted(line.strip())]


def each(count: int, act) -> None:
    for i in range(count):
        act(i, "x")


def options(found, name: str) -> None:
    found.append((name, name or ""))


def words(text):
    return text.lower().split()


def tabs(text):
    return text.expandtabs(4)
