import csv
import io

TEXT = 'name,note\nann,"two\nlines"\n\nbob,x\n'


def rows(text: str) -> list[list[str]]:
    return [row for row in csv.reader(io.StringIO(text)) if row]


def numbered(text: str) -> None:
    reader = csv.reader(io.StringIO(text))
    print(reader.line_num)
    header = next(reader)
    print(header, reader.line_num)
    kept: list[list[str]] = []
    for row in reader:
        if not row:
            print("blank at", reader.line_num)
            continue
        print(f"{reader.line_num}: {row}")
        kept.append(row)
    print(reader.line_num, kept, next(reader, None))
    try:
        next(reader)
    except StopIteration:
        print("stopped at", reader.line_num)


def failing(lines: list[str]) -> None:
    reader = csv.reader(lines)
    try:
        for row in reader:
            print(row, reader.line_num)
        print("whole")
    except csv.Error:
        print("bad line", reader.line_num)


def before_the_error(text: str) -> None:
    try:
        for row in csv.reader(text.split("|")):
            print(row)
    except csv.Error:
        print("stopped")


def keyed(text: str) -> None:
    people = csv.DictReader(io.StringIO(text))
    print(people.line_num, people.fieldnames, people.line_num)
    first = next(people)
    print(first["name"], people.line_num)
    for person in people:
        print(people.line_num, person["name"], person["note"])
    print(people.line_num, next(people, None))


def without_rows(text: str) -> None:
    people = csv.DictReader(io.StringIO(text))
    for person in people:
        print(person, people.line_num)
    print(people.line_num, next(people, None))


def once(text: str) -> None:
    people = csv.DictReader(io.StringIO(text), delimiter=",")
    for person in people:
        print([person[name] for name in people.fieldnames or []])
    print(len([person for person in people]))
    count = 0
    for _ in csv.DictReader(io.StringIO(text)):
        count += 1
    print(count)


def written() -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["a", 1])
    return buffer.getvalue()


def main() -> None:
    print(rows(TEXT))
    numbered(TEXT)
    numbered("only\n")
    failing(["a,b", "c\nd", "e"])
    failing(["a,b"])
    before_the_error("a|b,c|d\ne|f")
    keyed(TEXT)
    without_rows("name,note\n")
    without_rows("name,note\n\n\n")
    once(TEXT)
    print(repr(written()))


if __name__ == "__main__":
    main()
