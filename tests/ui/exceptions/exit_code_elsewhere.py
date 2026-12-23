def main() -> None:
    try:
        print(int("x"))
    except ValueError as e:
        print(e.code)


if __name__ == "__main__":
    main()
