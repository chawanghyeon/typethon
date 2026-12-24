STOCK: dict[str, int] = {}
added = 0


def put(name: str) -> None:
    STOCK[name] = 1


def count() -> int:
    global added
    added += 1
    STOCK["count"] = added
    return added
