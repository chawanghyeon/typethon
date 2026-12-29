from bisect import bisect_left, bisect_right, insort
from itertools import accumulate


def main() -> None:
    print(list(accumulate([1, 2, 3], initial=10)))
    print(list(accumulate([1, 2, 3], max, initial=2)))
    print(list(accumulate([1, 2, 3], lambda a, b: a * b, initial=2)))
    print(list(accumulate([1.5, 2.5], initial=0.0)))
    xs = [1, 3, 5]
    print(bisect_right(xs, 2.5), bisect_left(xs, 3.0))
    ys = [1.0, 2.0]
    insort(ys, 1.5)
    print(ys)
    print(
        list(accumulate([1.5, 2.5])),
        list(accumulate(["a", "b"])),
        list(accumulate(["a", "bcd"], lambda n, w: n + len(w), initial=0)),
    )
    for a, b in zip([1, 2], accumulate([3, 4]), strict=False):
        print(a, b)
    print(bisect_right([1.5], 2), bisect_right([(1, "a"), (2, "b")], (2, "a")), bisect_right(["a", "c"], "b"))
    none: list[int] = []
    print(list(accumulate(none)), list(accumulate(none, initial=3)))


if __name__ == "__main__":
    main()
