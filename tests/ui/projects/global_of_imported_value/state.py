level = 1
seen = 0
names: list[str] = []


def shown() -> str:
    return f"state has {level} {seen} {names}"
