from bisect import insort, insort_left, insort_right


def shown(x: int) -> int:
    print("key of", x)
    return -x


def main() -> None:
    xs = [9, 5, 1]
    insort(xs, 7, key=shown)
    print(xs)
    try:
        insort(xs, 6, -1, key=shown)
    except ValueError as e:
        print(e)
    try:
        insort_left(xs, 4, lo=-2, key=shown)
    except ValueError as e:
        print(e)
    try:
        insort_right(xs, 3, lo=-3, key=shown)
    except ValueError as e:
        print(e)
    print(xs)


if __name__ == "__main__":
    main()
