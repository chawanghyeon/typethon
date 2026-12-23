from typethon import inout


def counted(xs: list[int]) -> int:
    total = 0
    for i in range(len(xs)):
        total += xs[i]
    return total


def windows(xs: list[int]) -> int:
    total = 0
    i = 0
    while i + 1 < len(xs):
        total += xs[i] * xs[i + 1]
        i += 1
    return total


def shrinking(xs: inout[list[int]]) -> int:
    total = 0
    for i in range(len(xs)):
        xs.pop()
        total += xs[i]
    return total


def other_list(xs: list[int], ys: list[int]) -> int:
    total = 0
    for i in range(len(ys)):
        total += xs[i]
    return total


def moved_index(xs: list[int], n: int) -> int:
    i = 0
    if i < len(xs):
        i = n
        return xs[i]
    return -1


def jumping(xs: list[int]) -> int:
    i = 0
    total = 0
    while i < len(xs):
        i += 5
        total += xs[i]
    return total


def twice(xs: inout[list[int]], i: int) -> int:
    xs[i] = xs[i] + 1
    return xs[i] + xs[i - 1]


def again_after_pop(xs: inout[list[int]], i: int) -> int:
    first = xs[i]
    xs.pop()
    return first + xs[i]


def conditioned(xs: list[int], i: int) -> int:
    if 0 <= i and i < len(xs):
        return xs[i]
    return -1


def names(words: list[str]) -> str:
    out = ""
    for i in range(len(words)):
        out += words[i] + words[len(words) - 1 - i]
    return out


def grid(rows: inout[list[list[int]]]) -> int:
    total = 0
    for i in range(len(rows)):
        for j in range(len(rows[i])):
            total += rows[i][j]
        rows[i].append(i)
        total += rows[i][len(rows[i]) - 1]
    return total


def attempt(label: str, xs: list[int], n: int) -> None:
    try:
        print(label, counted(xs), windows(xs), other_list(xs, xs[:n]), moved_index(xs, n))
    except IndexError as e:
        print(label, "IndexError", e)


def attempt_shrinking(xs: inout[list[int]]) -> None:
    try:
        print(shrinking(xs))
    except IndexError as e:
        print("shrinking", e)


def attempt_jumping(xs: list[int]) -> None:
    try:
        print(jumping(xs))
    except IndexError as e:
        print("jumping", e)


def attempt_twice(i: int) -> None:
    try:
        print(twice([4, 5, 6], i))
    except IndexError as e:
        print("twice", i, e)


def attempt_pop(xs: inout[list[int]], i: int) -> None:
    try:
        print(again_after_pop(xs, i))
    except IndexError as e:
        print("pop", i, e)


def main() -> None:
    attempt("a", [1, 2, 3, 4], 2)
    attempt("b", [1, 2, 3, 4], 9)
    attempt("c", [9], 0)
    attempt_shrinking([1, 2, 3, 4])
    attempt_shrinking([7])
    attempt_shrinking([7, 8])
    attempt_shrinking([])
    attempt_jumping([1, 2, 3])
    attempt_jumping([5, 6, 7, 8, 9, 10, 11])
    attempt_jumping([0])
    attempt_jumping([])
    for i in [0, 1, -1, 2, 3]:
        attempt_twice(i)
    for i in [0, 1, 2, -1, -3, 3]:
        attempt_pop([1, 2, 3], i)
    for i in [0, 2, 3, -1]:
        print(conditioned([5, 6, 7], i))
    print(names(["a", "bb", "ccc"]), names(["z"]))
    print(grid([[1, 2], [3], [4, 5, 6]]))
    try:
        print(other_list([1, 2], [0, 0, 0]))
    except IndexError as e:
        print("other", e)


if __name__ == "__main__":
    main()
