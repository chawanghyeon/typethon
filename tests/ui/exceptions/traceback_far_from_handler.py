import traceback


def report() -> None:
    print("failed")
    traceback.print_exc()


def main() -> None:
    try:
        print(int("x"))
    except ValueError:
        report()


if __name__ == "__main__":
    main()
