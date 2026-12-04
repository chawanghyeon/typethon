def f(x: int, y: int = x) -> None:
    print(x, y)


def main() -> None:
    f(1)
