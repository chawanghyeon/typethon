import copy


def unpacked(rows: list[list[int]], more: dict[str, list[int]]) -> None:
    first = rows[0]
    one = [[1], *[first.copy()]]
    out: list[list[int]] = [[0]]
    out.extend([first.copy()])
    out += [first.copy()]
    out[1:1] = [first.copy()]
    two = [[5]] + [first.copy()]  # noqa: RUF005
    three = {"a": [1], **{"b": first.copy()}}
    four = {"a": [1]} | {"b": first.copy()}
    four.update({"c": first.copy()})
    five = ([1], *[first.copy()])
    six = [*[[1]], *(first.copy(), first.copy())]
    print(one, out, two, three, four, five, six)
    seven = [[1], *[r.copy() for r in rows]]
    eight = {"a": [1], **{k: v.copy() for k, v in more.items()}}
    out.extend([r.copy() for r in rows])
    out.extend(r.copy() for r in rows)
    print(seven, eight, out)
    nine = [[1], *([first.copy()] if rows else [])]
    ten = [[1], *copy.deepcopy(rows)[:1]]
    print(nine, ten)


def main() -> None:
    k = [[2], [3]]
    unpacked(k, {"z": [9]})
    print(k)


if __name__ == "__main__":
    main()
