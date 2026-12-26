import uuid
from decimal import Decimal, InvalidOperation

NUMBERS = (
    *(" 12 ", "\t1\n", "\x0b1\x0c", "\x1c1", "1\x1f", "\x1f\u0661", "\x851\xa0", "\u2003\u0663\u3000"),
    *("1 2", "\u0661\u0662", "1_0", "_1", "1__0", "", "\x1f", "\x7f1", "1\0", "\u0661\u066b5", "é"),
)
UUIDS = (
    *("é" * 32, "é" * 16, "1" * 31 + "\u0663", "1" * 31 + "\x85", "0x" + "1" * 30, "'" * 32, "1_" * 16),
    *("1" * 30 + "_1", "0x_" + "1" * 29, "_" + "1" * 31, "0" * 32, "+" + "f" * 31, " " * 32, "0x" + "_" * 30),
    *("{" + "Ab" * 16 + "}", "urn:uuid:" + "cd" * 16, "1" * 31 + "\0", "1" * 31 + "\n", "\x1f" + "1" * 31),
)


def tried(kind: str, text: str) -> str:
    try:
        if kind == "int":
            return repr(int(text))
        if kind == "float":
            return repr(float(text))
        return repr(uuid.UUID(text))
    except ValueError as e:
        return str(e)


def decimal(text: str) -> str:
    try:
        return repr(Decimal(text))
    except InvalidOperation:
        return "InvalidOperation"


def main() -> None:
    for text in NUMBERS:
        print(ascii(text), tried("int", text), tried("float", text), decimal(text))
    for text in UUIDS:
        print(ascii(text), tried("uuid", text))


if __name__ == "__main__":
    main()
