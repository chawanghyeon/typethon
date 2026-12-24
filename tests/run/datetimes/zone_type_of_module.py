import datetime


def shown(when: datetime.datetime, zone: datetime.tzinfo | None) -> str:
    return when.replace(tzinfo=zone).isoformat()


def main() -> None:
    now = datetime.datetime(2024, 1, 2, tzinfo=datetime.UTC)
    print(shown(now, None), shown(now, now.tzinfo))


if __name__ == "__main__":
    main()
