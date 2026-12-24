from datetime import datetime, timezone


def zone(known: bool) -> timezone | None:
    return timezone.utc if known else None


def main() -> None:
    print(datetime(2024, 1, 2, tzinfo=zone(True)))


if __name__ == "__main__":
    main()
