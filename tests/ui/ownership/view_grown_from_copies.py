import csv
import io


def export(text: str) -> str:
    rows = list(csv.reader(io.StringIO(text)))
    header = rows[0]
    kept = [header]
    kept.extend(rows[1:3])
    out = io.StringIO()
    csv.writer(out).writerows(kept)
    return out.getvalue()


def picked(rows: list[list[int]]) -> list[list[int]]:
    best = [rows[0], rows[1]]
    for r in rows[2:]:
        if len(r) > 1:
            best.append(r)
    return best


def main() -> None:
    print(export("a,b\n1,2\n3,4\n5,6\n"))
    print(picked([[1], [2], [3, 4], [5]]))


if __name__ == "__main__":
    main()
