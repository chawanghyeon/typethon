import csv


def main() -> None:
    w = csv.writer("out.csv")
    w.writerow(["a"])


if __name__ == "__main__":
    main()
