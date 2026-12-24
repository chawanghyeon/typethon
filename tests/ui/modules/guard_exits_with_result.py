import sys


def main(argv=None):
    args = argv or ["a", "b"]
    if len(args) > 5:
        return 1
    print(f"{main.__name__ if False else 'ran'} {len(args)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
