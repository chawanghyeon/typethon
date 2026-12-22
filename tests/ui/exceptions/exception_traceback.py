import traceback


def main() -> None:
    try:
        raise ValueError("x")
    except ValueError:
        print(traceback.format_exc())


if __name__ == "__main__":
    main()
