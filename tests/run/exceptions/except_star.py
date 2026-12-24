def fail(kinds: list[str]) -> None:
    found: list[Exception] = []
    for kind in kinds:
        if kind == "value":
            found.append(ValueError("bad value"))
        elif kind == "type":
            found.append(TypeError("bad type"))
        elif kind == "key":
            found.append(KeyError("k"))
        else:
            found.append(RuntimeError(kind))
    if found:
        raise ExceptionGroup("several", found)


def shown(errors: tuple[Exception, ...]) -> str:
    return ", ".join([f"{type(e).__name__}({e})" for e in errors])


def handle(kinds: list[str]) -> None:
    try:
        fail(kinds)
    except* ValueError as eg:
        print("value:", eg, shown(eg.exceptions))
    except* (TypeError, KeyError) as eg:
        print("type or key:", eg, shown(eg.exceptions))
    else:
        print("nothing failed")
    finally:
        print("done", len(kinds))


def naked(text: str) -> None:
    try:
        if text == "value":
            raise ValueError("alone")
        raise KeyError(text)
    except* ValueError as eg:
        print("wrapped", type(eg).__name__, repr(eg.message), str(eg), shown(eg.exceptions))


def parsed(text: str) -> int:
    try:
        n = int(text)
    except* ValueError:
        n = -1
    return n


def first(s: str) -> None:
    try:
        print(s[0])
    except* IndexError:
        print("none")


def main() -> None:
    cases = [["value"], ["type", "value", "key", "value"], [], ["other", "value"], ["other", "more"]]
    for kinds in cases:
        try:
            handle(kinds)
        except ExceptionGroup as left:
            print("left:", left, shown(left.exceptions))
    naked("value")
    try:
        naked("missing")
    except KeyError as e:
        print("not wrapped", type(e).__name__, e)
    print(parsed("12"), parsed("x"))
    first("")
    first("abc")


if __name__ == "__main__":
    main()
