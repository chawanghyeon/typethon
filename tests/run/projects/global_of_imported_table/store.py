items: list[str] = ["first"]
table = {"a": 1}


def shown() -> str:
    return ",".join(items) + str(table)
