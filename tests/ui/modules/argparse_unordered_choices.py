import argparse

SPORTS = {"golf", "tennis"}


def main() -> None:
    parser = argparse.ArgumentParser(prog="p")
    parser.add_argument("--sport", choices=SPORTS)
    parser.add_argument("--other", choices=list(SPORTS))
    print(parser.parse_args([]).sport)


if __name__ == "__main__":
    main()
