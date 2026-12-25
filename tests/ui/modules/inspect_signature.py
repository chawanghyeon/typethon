import inspect


def main() -> None:
    """Prints its documentation."""
    print(inspect.getdoc(main))
    print(inspect.signature(main))


if __name__ == "__main__":
    main()
