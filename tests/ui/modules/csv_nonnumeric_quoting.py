import csv


def main() -> None:
    with open("in.csv") as f:
        for row in csv.reader(f, quoting=csv.QUOTE_NONNUMERIC):
            print(row)


if __name__ == "__main__":
    main()
