import csv
import tempfile


def read(path):
    with open(path) as f:
        for row in csv.DictReader(f):
            try:
                return {"month": row["month"], "amount": float(row["amount"]), "flag": row.get("flag", "no")}
            except ValueError:
                return None
    return None


def write(month, amount):
    print(month, str(amount))


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        with open(f"{folder}/held.csv", "w") as f:
            f.write("month,amount\nmay,2.5\n")
        budget = read(f"{folder}/held.csv")
    if not budget:
        return
    budget["flag"] = "yes"
    write(budget["month"], budget["amount"])


if __name__ == "__main__":
    main()
