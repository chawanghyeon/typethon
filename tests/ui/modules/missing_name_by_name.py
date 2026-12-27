try:
    from os import name_that_never_was as found
except ImportError as problem:
    found = str(problem)


def main() -> None:
    print(found)


if __name__ == "__main__":
    main()
