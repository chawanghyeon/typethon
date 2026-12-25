import csv
import sys
from typing import Any


def put(w: Any, row: list[str]) -> None:  # noqa: ANN401
    w.writerow(row)


def typed(w: csv.DictWriter) -> None:
    w.writeheader()


def main() -> None:
    w = csv.writer(sys.stdout)
    put(w, ["a"])
    write = w.writerow
    write(["b"])


if __name__ == "__main__":
    main()
