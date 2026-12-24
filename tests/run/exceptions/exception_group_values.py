def made(text: str) -> Exception:
    return ExceptionGroup(text, [ValueError("a"), TypeError("b")])


def main() -> None:
    group = ExceptionGroup("many", [ValueError("a"), TypeError("b")])
    print(group)
    print(repr(group))
    print(group.message, len(group.exceptions), type(group.exceptions[1]).__name__)
    print(isinstance(group, ExceptionGroup), isinstance(group, Exception), isinstance(group, ValueError))
    one = ExceptionGroup("one", [KeyError("k")])
    print(one, repr(one))
    print(repr(ExceptionGroup("tuple", (ValueError("a"),))))
    items: list[Exception] = [ValueError("x")]
    nested = ExceptionGroup("outer", [ExceptionGroup("inner", items), RuntimeError("y")])
    items.append(ValueError("z"))
    print(len(items), nested.exceptions[0], repr(nested.exceptions[1]))
    print(type(BaseExceptionGroup("plain", [ValueError("v")])).__name__)
    empty: list[Exception] = []
    try:
        print(ExceptionGroup("none", empty))
    except ValueError as e:
        print("ValueError:", e)
    try:
        print(ExceptionGroup("exit", [SystemExit("stop")]))  # type: ignore
    except TypeError as e:
        print("TypeError:", e)
    try:
        raise BaseExceptionGroup("base", [SystemExit("stop"), ValueError("v")])
    except BaseExceptionGroup as eg:
        print(type(eg).__name__, eg, isinstance(eg, ExceptionGroup), type(eg.exceptions[0]).__name__)
    kept = made("kept")
    try:
        raise kept
    except ExceptionGroup as eg:
        print("caught", eg)
        print([type(e).__name__ for e in eg.exceptions])
    try:
        raise ValueError("no group")
    except Exception as e:
        try:
            print(len(e.exceptions))  # type: ignore
        except AttributeError as missing:
            print(missing)


if __name__ == "__main__":
    main()
