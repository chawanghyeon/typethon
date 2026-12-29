def read(text, errors):
    out = []
    for number, line in enumerate(text.splitlines(), start=1):
        try:
            out.append(int(line))
        except ValueError as e:
            errors.append((number, str(e)))
    return out


def note(seen, name):
    seen.add(name)


def count(table, name):
    table[name] = table.get(name, 0) + 1


def main() -> None:
    errors = []
    seen = set()
    table = {}
    for text in ["1\nx", "3"]:
        found = read(text, errors)
        note(seen, text)
        count(table, text)
        print(found)
    for number, reason in errors:
        print(number, reason)
    print(sorted(seen), table)


if __name__ == "__main__":
    main()
