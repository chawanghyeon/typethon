def named_twice(n: int) -> None:
    e = [n]
    print(e)
    xs = [n, n, n]
    print(xs)
    try:
        raise ValueError("x")
    except ValueError as e:
        print("handling", e)
        raise KeyError("y")  # noqa: B904


def named_in_a_loop(n: int) -> int:
    e = [n]
    total = len(e)
    for i in range(n):
        try:
            row = [i, i + 1]
            try:
                raise ValueError(str(i))
            except ValueError as e:
                print("row", row, e)
                raise KeyError(i)  # noqa: B904
        except KeyError as k:
            total += 1
            print("outer", k)
    return total


def close(n: int) -> None:
    if n > 0:
        raise ValueError("close")


def load(n: int) -> list[int]:
    try:
        return [n, n]
    finally:
        close(n)


def retried(n: int) -> list[int]:
    for i in range(n, -1, -1):
        try:
            try:
                return [i, i, i]
            finally:
                close(i)
        except ValueError as err:
            print("retry", i, err)
    return []


class Guard:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __enter__(self) -> int:
        return self.n

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        close(self.n)


def guarded(n: int) -> str:
    with Guard(n) as got:
        return f"value {got}"


def replaced(n: int) -> list[str]:
    try:
        with Guard(n) as got:
            return [str(got), "first"]
    except ValueError:
        return ["second"]


def main() -> None:
    try:
        named_twice(1)
    except KeyError as k:
        print("caught", k)
    print(named_in_a_loop(3))
    for n in range(2):
        try:
            print(load(n))
            print(guarded(n))
        except ValueError as err:
            print("caught", err)
    try:
        print(guarded(1))
    except ValueError as err:
        print("caught", err)
    print(retried(2))
    print(replaced(0), replaced(1))


if __name__ == "__main__":
    main()
