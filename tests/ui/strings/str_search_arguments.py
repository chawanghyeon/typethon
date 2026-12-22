def start_is_a_str(s: str) -> int:
    return s.find("a", "b")


def prefix_is_an_int(s: str) -> bool:
    return s.startswith(1)


def find_is_a_tuple(s: str) -> int:
    return s.find(("a", "b"))


def count_has_no_argument(s: str) -> int:
    return s.count()


def rfind_has_four(s: str) -> int:
    return s.rfind("a", 1, 2, 3)


def tabsize_is_a_str(s: str) -> str:
    return s.expandtabs("x")


def prefix_to_remove_is_a_tuple(s: str) -> str:
    return s.removeprefix(("a", "b"))


def tuple_of_ints(s: str) -> bool:
    return s.endswith((1, 2))


def main() -> None:
    print(start_is_a_str("a"))


if __name__ == "__main__":
    main()
