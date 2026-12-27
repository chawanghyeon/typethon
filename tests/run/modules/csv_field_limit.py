import csv
import io


def tried(lines: list[str], strict: bool = False) -> None:
    rows = csv.reader(lines, strict=strict)
    while True:
        try:
            print(next(rows), rows.line_num)
        except csv.Error as e:
            print("error", e, rows.line_num)
        except StopIteration:
            return


def main() -> None:
    print(csv.field_size_limit())
    print(csv.field_size_limit(5), csv.field_size_limit())
    tried(["12345,ab,\n", "123456,ab\n", "ab,123456\n", "last,1\n"])
    tried(['"12345",ab\n', '"123456",ab\n', '"12""45"\n', '"12""456"\n', '"123"45\n', '"123"456\n', "last\n"])
    tried(['"123\n', '4"\n', '"123\n', '45",x\n', "last\n"])
    tried(['"123456"7\n', '"12"3\n', "last\n"], strict=True)
    try:
        for row in csv.DictReader(io.StringIO("a,b\n1,2\n1,234567\n")):
            print(row["b"])
    except csv.Error as e:
        print("error", e)
    print(csv.field_size_limit(200), csv.field_size_limit())
    tried(["1234567,ab\n"])


if __name__ == "__main__":
    main()
