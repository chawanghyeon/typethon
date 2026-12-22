def main() -> None:
    names = {"first": "Ada", "last": "Lovelace"}
    print("{first} {last}".format_map(names))
    print("{last}, {first}!".format_map(names))
    print("{first:>8}|{last:<10}|".format_map(names))
    print("{first!r}".format_map(names))
    counts = {"a": 1, "b": 22}
    print("{a:03d} {b:5d} {a}".format_map(counts))
    scores = {"x": 1.5, "y": 2.25}
    print("{x:.2f} / {y:8.3f}".format_map(scores))
    lists = {"v": [1, 2, 3]}
    print("{v[1]} {v!s}".format_map(lists))
    print("no fields {{literal}}".format_map(names))
    print(format(255, "x"), format(255, "#010b"), format(3.14159, ".2f"), format("ab", ">5"), format(7))
    print(format(True), format("x"), format(2.5), format(-3, "05d"))
    print(ascii("plain"), ascii("caf\u00e9"), ascii("\u4e2d\U0001f600"), ascii(12), ascii(["\u00e9", "b"]))
    try:
        print("{missing}".format_map(names))
    except KeyError as e:
        print("KeyError:", e)


if __name__ == "__main__":
    main()
