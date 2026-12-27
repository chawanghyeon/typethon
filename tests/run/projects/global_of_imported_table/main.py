from spare import count
from store import items, shown
from store import table as held

items += ["loaded"]


def record(name: str) -> None:
    global items
    items.append(name)
    items += [name.upper()]


def put(name: str) -> None:
    global held
    held[name] = len(items)


def main() -> None:
    record("second")
    put("b")
    print(shown(), count(), len(items), held)


if __name__ == "__main__":
    main()
