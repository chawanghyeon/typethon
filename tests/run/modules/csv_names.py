import shutil
import tempfile
from csv import DictReader, reader, writer
from pathlib import Path


def main() -> None:
    root = Path(tempfile.mkdtemp())
    try:
        target = root / "names.csv"
        with target.open("w", newline="") as f:
            w = writer(f, delimiter="|", lineterminator="\n")
            w.writerow(["id", "name"])
            w.writerow(["1", "ann"])
            w.writerows([["2", "bob"], ["3", "a|b"]])
        with target.open(newline="") as f:
            rd = reader(f, delimiter="|")
            print(next(rd))
            for row in rd:
                print(row)
        with open(target, newline="") as f:
            for entry in DictReader(f, delimiter="|"):
                print(entry["id"], entry["name"])
        print(target.read_text().splitlines())
    finally:
        shutil.rmtree(root)


if __name__ == "__main__":
    main()
