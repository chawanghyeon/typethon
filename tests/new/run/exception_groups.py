def fail(kinds: str) -> None:
    found: list[Exception] = []
    for kind in kinds:
        if kind == "v":
            found.append(ValueError("value"))
        elif kind == "k":
            found.append(KeyError("key"))
        else:
            found.append(ExceptionGroup("inner", [TypeError(kind), ValueError("deep")]))
    if found:
        raise ExceptionGroup("several", found)


def handled(kinds: str) -> int:
    seen = 0
    try:
        fail(kinds)
    except* ValueError as group:
        print("values", repr(group))
        seen += len(group.exceptions)
    except* KeyError:
        raise
    else:
        print("nothing")
    return seen


def main() -> None:
    for kinds in ("", "v", "vkv", "xv", "k"):
        try:
            print(kinds, handled(kinds))
        except ExceptionGroup as left:
            print("left", repr(left))


if __name__ == "__main__":
    main()
