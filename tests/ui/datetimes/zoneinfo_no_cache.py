from zoneinfo import ZoneInfo


def main() -> None:
    print(ZoneInfo.no_cache("UTC"))


if __name__ == "__main__":
    main()
