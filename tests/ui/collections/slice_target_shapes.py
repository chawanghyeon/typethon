def from_str() -> None:
    xs = [1, 2, 3]
    xs[1:] = "ab"


def from_float() -> None:
    xs = [1, 2, 3]
    xs[1:] = [1.5]


def from_tuple() -> None:
    xs = [1, 2, 3]
    xs[1:] = (1, 2)


def str_bound() -> None:
    xs = [1, 2, 3]
    xs["a":] = [1]


def float_step() -> None:
    xs = [1, 2, 3]
    xs[::2.5] = [1]


def of_str() -> None:
    s = "abc"
    s[1:] = "x"


def of_tuple() -> None:
    t = (1, 2, 3)
    t[1:] = (4,)


def del_tuple() -> None:
    t = (1, 2, 3)
    del t[1:]


def tuple_bound() -> None:
    t = (1, 2, 3)
    n = 1
    print(t[n:])


def tuple_step() -> None:
    t = (1, 2, 3)
    print(t[::0])


def tuple_empty() -> None:
    t = (1, 2, 3)
    print(t[2:2])


def tuple_type() -> None:
    u = (1, "a")
    print(u["a":])


def of_dict() -> None:
    d = {1: 2}
    d[1:2] = 3


def del_name() -> None:
    xs = [1, 2, 3]
    del xs


def del_str() -> None:
    s = "abc"
    del s[0:1]


def in_tuple() -> None:
    xs = [1, 2, 3]
    n = 0
    xs[1:2], n = [1], 2


def in_for() -> None:
    xs = [1, 2, 3]
    for xs[1:] in [[1]]:
        print(xs)


def main() -> None:
    pass


if __name__ == "__main__":
    main()
