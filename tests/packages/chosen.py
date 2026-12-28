import tinypkg


def later(text: str) -> str:
    print("later", text)
    return text


def both(key: str) -> str | None:
    name: str | None = tinypkg.found(key) and tinypkg.found("ann")
    return name


def either(first: str, second: str) -> str:
    name: str = tinypkg.found(first) or tinypkg.found(second) or later("none")
    return name


def every(first: str, second: str) -> int | None:
    port: int | None = tinypkg.found(first) and tinypkg.found(second) and tinypkg.found("web")
    return port


def both_or(first: str, second: str) -> str:
    name: str = (tinypkg.found(first) and tinypkg.found(second)) or later("none")
    plain: str = (tinypkg.found(first) and tinypkg.found(second)) or "plain"
    return f"{name} {plain}"


def either_and(first: str, second: str) -> str | None:
    name: str | None = (tinypkg.found(first) or tinypkg.found(second)) and later("text")
    return name


def or_both(first: str, second: str) -> str | None:
    name: str | None = tinypkg.found(first) or (tinypkg.found(second) and later("text"))
    return name


def picked(wanted: bool, key: str) -> str:
    name: str = (tinypkg.found(key) or "none") if wanted else (tinypkg.found(key) and tinypkg.found("ann"))
    return name


def picked_first(wanted: bool) -> str | None:
    text: str | None = (tinypkg.found("web") if wanted else tinypkg.found("missing")) and "text"
    return text


def empty_values() -> None:
    size: str = tinypkg.add(0, 0) or later("zero")
    names: str = tinypkg.names() or later("empty")
    asked: str = tinypkg.Asked("left") or tinypkg.Asked("right") or "asked"  # type: ignore
    rows: list[str] = tinypkg.names("a", "b") or ["none"]
    print(size, names, asked, rows)


def port_of(key: str) -> int:
    return tinypkg.found(key) or 80


def in_a_loop(keys: list[str]) -> None:
    for key in keys:
        port: int | None = tinypkg.found(key) and 443
        print(key, port)


def main() -> None:
    print(both("web"), both("ann"), both("missing"), both("empty"))
    print(either("missing", "empty"), either("missing", "ann"), either("ann", "web"))
    print(every("ann", "ann"), every("missing", "ann"), every("web", "missing"))
    print(both_or("web", "ann"), both_or("empty", "ann"), both_or("web", "empty"))
    print(either_and("web", "ann"), either_and("missing", "web"), either_and("missing", "empty"))
    print(or_both("ann", "web"), or_both("missing", "web"), or_both("missing", "empty"), or_both("empty", "missing"))
    print(picked(True, "ann"), picked(True, "empty"), picked(False, "web"), picked_first(True), picked_first(False))
    empty_values()
    print(port_of("web"), port_of("empty"), later(tinypkg.found("missing") or "argument"))
    in_a_loop(["web", "missing", "ann"])
