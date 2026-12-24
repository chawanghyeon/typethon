from typethon import borrow, inout, own

data = [1, 2, 3]


def drop_all() -> None:
    global data
    data.clear()


def last_after_drop() -> int:
    n = len(data)
    drop_all()
    return data[n - 1]


def guarded_after_drop() -> int:
    n = len(data)
    if n > 0:
        drop_all()
        return data[n - 1]
    return -1


def counted_after_drop() -> int:
    n = len(data)
    drop_all()
    total = 0
    for i in range(n):
        total += data[i]
    return total


def same(xs: list[int]) -> borrow[list[int]]:
    return xs


def clear_through(xs: own[list[int]], keep: int) -> int:
    n = len(xs)
    r = same(xs)
    r.clear()
    if n > 0:
        return xs[n - 1] + keep
    return keep


def refill(xs: inout[list[int]], n: int) -> int:
    total = 0
    for i in range(len(xs)):
        total += xs[i]
        if i == 0:
            xs.clear()
            xs.extend([7] * n)
    return total


def attempt(label: str, ok: bool) -> None:
    try:
        if label == "last":
            print(label, last_after_drop())
        elif label == "guarded":
            print(label, guarded_after_drop())
        else:
            print(label, counted_after_drop())
    except IndexError as e:
        print(label, "IndexError", e, ok)


def attempt_clear(xs: own[list[int]], keep: int) -> None:
    try:
        print("clear", clear_through(xs, keep))
    except IndexError as e:
        print("clear", "IndexError", e)


def attempt_refill(xs: inout[list[int]], n: int) -> None:
    try:
        print("refill", refill(xs, n))
    except IndexError as e:
        print("refill", "IndexError", e)


def main() -> None:
    global data
    attempt("last", True)
    print(len(data))
    attempt("last", False)
    data.extend([4, 5])
    attempt("guarded", True)
    print(len(data))
    attempt("guarded", False)
    data.extend([6, 7, 8])
    attempt("counted", True)
    print(len(data))
    attempt_clear([1, 2, 3], 10)
    attempt_clear([], 10)
    attempt_refill([1, 2, 3], 1)
    attempt_refill([1, 2, 3], 5)
    attempt_refill([1], 0)


if __name__ == "__main__":
    main()
