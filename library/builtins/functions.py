from typing import NoReturn


class Callable[F]:
    pass


class Closure[F](Callable[F]):
    pass


def never_called() -> NoReturn:
    raise RuntimeError("this function has no body")


def listed_names(names: list[str]) -> str:
    shown = [repr(name) for name in names]
    if len(shown) < 3:
        return " and ".join(shown)
    return ", ".join(shown[:-1]) + ", and " + shown[-1]


def lacking[T](table: dict[str, T], name: str, wanted: str, how: str) -> None:
    lacks = [one for one in wanted.split() if one not in table]
    if lacks:
        many = "argument" if len(lacks) == 1 else "arguments"
        raise TypeError(f"{name}() missing {len(lacks)} required {how} {many}: {listed_names(lacks)}")


def check_keywords[T](
    table: dict[str, T],
    name: str,
    placed: str,
    written: str,
    known: str,
    needed: str,
    needed_by_name: str,
    takes_rest: bool,
) -> bool:
    for key in table:
        if key in written.split():
            raise TypeError(f"__main__.{name}() got multiple values for keyword argument '{key}'")
    for key in table:
        if key in placed.split():
            raise TypeError(f"{name}() got multiple values for argument '{key}'")
        if not takes_rest and key not in known.split():
            raise TypeError(f"{name}() got an unexpected keyword argument '{key}'")
    lacking(table, name, needed, "positional")
    lacking(table, name, needed_by_name, "keyword-only")
    return True


def other_keywords[T](table: dict[str, T], known: str) -> dict[str, T]:
    names = known.split()
    return {key: value for key, value in table.items() if key not in names}
