def main() -> None:
    try:
        raise DeprecationWarning("old")
    except Warning as e:
        print(type(e).__name__, e)
    try:
        raise UnicodeTranslateError("aéb", 1, 2, "no")
    except UnicodeError as e:
        print(e)
    try:
        raise UnicodeTranslateError("aéb", 0, 2, "no")
    except ValueError as e:
        print(e)
    try:
        raise UnboundLocalError("x")
    except NameError as e:
        print(repr(e))
    try:
        raise ModuleNotFoundError("x")
    except ImportError as e:
        print(repr(e))
    try:
        raise TabError("t")
    except SyntaxError as e:
        print(repr(e), str(e))


if __name__ == "__main__":
    main()
