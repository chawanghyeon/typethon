import os

MISSING = "TYPETHON_NO_SUCH_VARIABLE"


def look(name: str) -> str | None:
    return os.environ.get(name)


def main() -> None:
    print(os.getenv(MISSING))
    print(os.getenv(MISSING, "fallback"))
    print(os.environ.get(MISSING))
    print(os.environ.get(MISSING, "d"))
    print(MISSING in os.environ, MISSING not in os.environ)
    value = os.getenv(MISSING)
    if value is None:
        print("unset")
    held = os.environ.get("PATH")
    other = os.environ.get(MISSING, "other")
    print(held is not None and len(held) > 0, other, look(MISSING))
    try:
        print(os.environ[MISSING])
    except KeyError as e:
        print("missing", e)
    print(os.getpid() > 0, len(os.getcwd()) > 0)


if __name__ == "__main__":
    main()
