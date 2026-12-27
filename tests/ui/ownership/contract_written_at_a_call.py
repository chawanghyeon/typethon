from typethon import inout, own


def add_total(row: inout[list[int]]) -> None:
    row.append(sum(row))


def kept(row: own[list[int]]) -> list[int]:
    return row


def main() -> None:
    row = [1, 2, 3]
    add_total(inout[row])
    print(row)
    print(kept(own(row)))


if __name__ == "__main__":
    main()
