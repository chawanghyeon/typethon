import json
from json import JSONDecodeError
from typing import Any


class BadFile(ValueError):
    pass


def read(text: str) -> str:
    try:
        value: Any = json.loads(text)
        return f"ok {value}"
    except json.JSONDecodeError as e:
        return f"{e} | {e.msg} | {e.lineno} {e.colno} {e.pos} | {type(e).__name__}"


def read_or_raise(text: str) -> list[int]:
    try:
        values: list[int] = json.loads(text)
        return values
    except JSONDecodeError as err:
        raise BadFile(f"bad: {err.msg}") from err


def kind(text: str) -> str:
    try:
        json.loads(text)
    except KeyError:
        return "key"
    except (OSError, json.JSONDecodeError) as e:
        return f"either {e}"
    except ValueError as e:
        return f"value {e}"
    return "none"


def as_value_error(text: str) -> str:
    try:
        json.loads(text)
    except ValueError as e:
        return f"{type(e).__name__} {isinstance(e, json.JSONDecodeError)}"
    return "none"


def main() -> None:
    for text in ["", "{", "[1, 2", '{"a": 1,}', "[1,\n 2,\n x]", '"é\\q"', "1 2", '{"a": ": line 3"} x', "null"]:
        print(read(text))
        print(kind(text), as_value_error(text))
    try:
        print(read_or_raise("[1, 2, 3]"))
        print(read_or_raise("[1, 2, 3"))
    except BadFile as e:
        print(e, repr(e.__cause__))


if __name__ == "__main__":
    main()
