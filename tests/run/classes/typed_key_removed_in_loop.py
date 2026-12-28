from typing import NotRequired, TypedDict


class Row(TypedDict):
    n: int
    note: NotRequired[str]


def main() -> None:
    row: Row = {"n": 0, "note": "a first note that lives on the heap"}
    for i in range(4):
        if "note" in row:
            print(row["note"])
            print(row["note"] + "!")
            del row["note"]
        else:
            row["note"] = "made in round " + str(i)


if __name__ == "__main__":
    main()
