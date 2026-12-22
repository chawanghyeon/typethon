import csv


def main() -> None:
    with open("out.csv", "w", newline="") as f:
        w = csv.writer(f)
        rows = [w]
        w.writerow(["a"])
        print(len(rows))


if __name__ == "__main__":
    main()
