from datetime import datetime, timedelta, tzinfo


class Local(tzinfo):
    def utcoffset(self, dt: datetime | None) -> timedelta:
        return timedelta(hours=9)


def main() -> None:
    print(Local())


if __name__ == "__main__":
    main()
