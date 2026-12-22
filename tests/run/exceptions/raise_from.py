class ConfigError(ValueError):
    pass


def parse(s: str) -> int:
    try:
        return int(s)
    except ValueError as err:
        raise ConfigError("bad number: " + s) from err


def lookup(table: dict[str, int], key: str) -> int:
    try:
        return table[key]
    except KeyError as err:
        raise ValueError(f"no {key}") from err


def hidden(s: str) -> int:
    try:
        return int(s)
    except ValueError:
        raise TypeError("hidden") from None


def same(s: str) -> int:
    try:
        return int(s)
    except ValueError as err:
        raise err from err


def nested(s: str) -> int:
    try:
        try:
            return int(s)
        except ValueError as inner:
            raise KeyError(s) from inner
    except KeyError as outer:
        raise RuntimeError("outer") from outer


def looped() -> None:
    for i in range(3):
        try:
            try:
                parse("y" * i)
            except ValueError as e:
                raise RuntimeError(str(e)) from e
        except RuntimeError as e:
            print("loop", i, e)


def main() -> None:
    for s in ["12", "x", ""]:
        try:
            print(parse(s))
        except ConfigError as e:
            print("config:", e)
    try:
        print(lookup({"a": 1}, "a"))
        print(lookup({"a": 1}, "b"))
    except ValueError as e:
        print("value:", e)
    try:
        hidden("q")
    except TypeError as e:
        print("type:", e)
    try:
        same("q")
    except ValueError as e:
        print("same:", e)
    try:
        nested("z")
    except RuntimeError as e:
        print("nested:", e)
    except KeyError as e:
        print("wrong handler", e)
    looped()


if __name__ == "__main__":
    main()
