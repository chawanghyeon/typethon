import os

ABSENT = os.getenv("TYPETHON_NO_SUCH_VARIABLE") is None
NAME = os.getenv("TYPETHON_NO_SUCH_VARIABLE", "default")
PARTS = os.environ.get("TYPETHON_NO_SUCH_VARIABLE", "a,b,c").split(",")
SET_LATER = os.environ.get("TYPETHON_NO_SUCH_VARIABLE")


def describe(extra: str) -> str:
    return NAME + ":" + extra + ":" + ",".join(PARTS)


def main() -> None:
    print(ABSENT, NAME, PARTS, SET_LATER)
    print(describe("x"))
    print(SET_LATER is None)


if __name__ == "__main__":
    main()
