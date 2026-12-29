LIMIT_DAYS = None
PREFIX = None
UNREAD = None


def expiry(now: int) -> int | None:
    if LIMIT_DAYS is None:
        return None
    return now + LIMIT_DAYS * 86400


def named(text: str) -> str:
    return text if PREFIX is None else PREFIX.upper() + text


def main() -> None:
    print(expiry(3), named("a"), UNREAD)


if __name__ == "__main__":
    main()
