import csv
import io


def cells(row: tuple[str, int]) -> list[str]:
    return [str(c) for c in row]


def main() -> None:
    row = ("a", 1, 2.5)
    for cell in row:
        print(cell, isinstance(cell, str))
    for i, cell in enumerate(row):
        print(i, cell)
    print(" ".join(str(c) for c in row))
    rows = [("x", 1), ("yy", 22)]
    widths = [1, 1]
    for r in rows:
        for i, c in enumerate(r):
            widths[i] = max(widths[i], len(str(c)))
        print("|".join(str(c).ljust(w) for c, w in zip(r, widths, strict=True)))
        print("|".join(map(str, r)), cells(r), list(r))
    print(widths, any(c == "x" for c in rows[0]))
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    for r in rows:
        w.writerow(r)
    w.writerows(rows)
    print(out.getvalue())
    pairs = [("a", True), ("b", False)]
    print([[str(v) for v in p] for p in pairs])


if __name__ == "__main__":
    main()
