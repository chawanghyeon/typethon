import time
from datetime import datetime


def main() -> None:
    for size in (1000, 3_000_000):
        text = "a" * size + "%Y"
        print(len(time.strftime(text)), len(datetime(2020, 1, 2).strftime(text)))
    print(repr(time.strftime("")), repr(time.strftime("%%")))


if __name__ == "__main__":
    main()
