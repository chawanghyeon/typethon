def main() -> None:
    try:
        raise ValueError("x")
    except ValueError as e:
        print(e.__traceback__)


if __name__ == "__main__":
    main()
