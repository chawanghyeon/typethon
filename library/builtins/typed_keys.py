class TypedKeys:
    @whole
    def copy(self) -> None: ...


def key_noted(order: str, key: str) -> str:
    return order if key in order.split(";") else order + key + ";"


def key_dropped(order: str, key: str) -> str:
    return "".join([one + ";" for one in key_list(order) if one != key])


def key_list(order: str) -> list[str]:
    return order[:-1].split(";") if order else []


def key_count(order: str) -> int:
    return order.count(";")


def key_shown(order: str, key: str) -> str:
    return f"'{key}': " if order.startswith(key + ";") else f", '{key}': "


def key_missing(key: str) -> None:
    raise KeyError(key)
