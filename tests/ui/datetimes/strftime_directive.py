from datetime import date


def main() -> None:
    print(date(2024, 1, 1).strftime("%q"))


if __name__ == "__main__":
    main()
