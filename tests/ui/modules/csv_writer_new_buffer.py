import csv
import io


def main() -> None:
    w = csv.writer(io.StringIO())
    w.writerow(["a"])


if __name__ == "__main__":
    main()
