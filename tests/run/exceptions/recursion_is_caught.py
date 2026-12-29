class Folder:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def path(self, depth: int) -> str:
        return self.name + "/" + self.path(depth + 1)


def deep(n: int) -> int:
    words = [str(n), "x"]
    return deep(n + 1) + len(words)


def even(n: int) -> bool:
    return n == 0 or odd(n - 1)


def odd(n: int) -> bool:
    return n != 0 and even(n - 1)


def main() -> None:
    try:
        print(deep(1))
    except RecursionError as e:
        print("deep", str(e).startswith("maximum recursion depth exceeded"))
    try:
        print(Folder("a").path(0))
    except RuntimeError as e:
        print("path", type(e).__name__)
    print(even(40), odd(40))
    try:
        print(even(10**9))
    except RecursionError:
        print("even")


if __name__ == "__main__":
    main()
