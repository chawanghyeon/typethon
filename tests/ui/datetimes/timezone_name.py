from datetime import timedelta, timezone


def main() -> None:
    print(timezone(timedelta(hours=1), 5))


if __name__ == "__main__":
    main()
