from dotenv import get_key, set_key


def main() -> None:
    set_key(".env", "A", "1")
    print(get_key(".env", "A"))


if __name__ == "__main__":
    main()
