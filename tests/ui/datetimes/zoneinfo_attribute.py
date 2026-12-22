from zoneinfo import ZoneInfo


def main() -> None:
    print(ZoneInfo("Asia/Seoul").offset)


if __name__ == "__main__":
    main()
