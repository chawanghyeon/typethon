def run(name: str, a: int, b: int) -> int:
    if name == "add":
        return a + b
    if name == "negate":
        return -a
    if name == "divide":
        return a // b
    if name == "climb":
        total = a
        i = 0
        while i < b:
            total += 1
            i += 1
        return total
    return a * b


def attempt(name: str, a: int, b: int) -> None:
    try:
        print(name, run(name, a, b))
    except OverflowError as e:
        print(name, "OverflowError:", e)


def main() -> None:
    least = -9223372036854775807 - 1
    attempt("add", 9223372036854775806, 1)
    attempt("add", 9223372036854775807, 1)
    attempt("negate", 5, 0)
    attempt("negate", least, 0)
    attempt("divide", least, -1)
    attempt("divide", 7, -2)
    attempt("climb", 9223372036854775800, 7)
    attempt("climb", 9223372036854775800, 8)
    attempt("mult", 3037000500, 3037000500)
    attempt("mult", 3037000499, 3037000499)


if __name__ == "__main__":
    main()
