class ConfigError(Exception):
    pass


def load(name: str) -> int:
    try:
        return {"a": 1}[name]
    except KeyError as err:
        raise ConfigError(f"no {name}") from err


def reread(name: str) -> int:
    try:
        return load(name)
    except ConfigError:
        raise RuntimeError("reread failed")  # noqa: B904


def quiet(name: str) -> int:
    try:
        return load(name)
    except ConfigError:
        raise RuntimeError("quiet") from None


def either(name: str) -> int:
    try:
        return load(name)
    except (ConfigError, KeyError) as err:
        print("either", type(err).__name__, err)
        return -1
    else:
        return 0
    finally:
        print("finally", name)


def main() -> None:
    try:
        load("b")
    except ConfigError as e:
        cause = e.__cause__
        print(type(e).__name__, e, cause is None)
        if cause is not None:
            print(type(cause).__name__, cause, e.__suppress_context__)
        e.add_note("while loading")
        e.add_note("second note")
        print(e.__notes__)
    try:
        reread("b")
    except RuntimeError as e:
        context = e.__context__
        print(e, context is not None, e.__cause__ is None, e.__suppress_context__)
        if context is not None:
            print(repr(context))
    try:
        quiet("b")
    except RuntimeError as e:
        print(e, e.__cause__ is None, e.__suppress_context__, e.__context__ is not None)
    print(either("a"), either("b"))
    try:
        print(ValueError("plain").__notes__)
    except AttributeError:
        print("no notes")


if __name__ == "__main__":
    main()
