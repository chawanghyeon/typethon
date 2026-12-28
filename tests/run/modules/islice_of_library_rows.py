import csv
import difflib
import io
from itertools import islice

TEXT = "id,name\r\n1,a\r\n2,b\r\n3,c\r\n4,d\r\n"


def main() -> None:
    reader = csv.reader(io.StringIO(TEXT))
    print(next(reader))
    for row in islice(reader, 2):
        print("head", row)
    for row in reader:
        print("rest", row)
    print([row[1] for row in islice(csv.reader(io.StringIO(TEXT)), 1, None, 2)])
    print(list(islice(csv.reader(["a,b", "c,d", "e,f"]), 1)))
    before, after = ["one\n", "two\n"], ["one\n", "three\n"]
    for line in islice(difflib.unified_diff(before, after, "x", "y"), 2, None):
        print(repr(line))


if __name__ == "__main__":
    main()
