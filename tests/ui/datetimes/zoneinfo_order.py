from zoneinfo import ZoneInfo


def main() -> None:
    print(ZoneInfo("UTC") < ZoneInfo("Asia/Seoul"))


if __name__ == "__main__":
    main()
