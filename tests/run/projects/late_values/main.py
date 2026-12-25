def report(name: str) -> str:
    from settings import ALIASES, DEFAULT, HEADERS, LIMITS, LOG_NAME, SLUG

    known = ALIASES.get(name, name)
    return f"{known} {DEFAULT.size} {HEADERS} {LIMITS} {LOG_NAME} {SLUG.sub('-', 'a b')}"


def main() -> None:
    print("start")
    print(report("s"))
    print(report("other"))


if __name__ == "__main__":
    main()
