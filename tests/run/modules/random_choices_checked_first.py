import random


def drawn(weights: list[int], k: int) -> str:
    names = ["a", "b", "c"]
    try:
        return str(random.choices(names, weights, k=k))
    except ValueError as e:
        return f"ValueError {e}"


def scaled(weights: list[float], k: int) -> str:
    try:
        return "".join(random.choices("a" + "b", weights=weights, k=k))
    except ValueError as e:
        return f"ValueError {e}"


def nothing(weights: list[int]) -> str:
    empty: list[int] = []
    try:
        return str(random.choices(empty, weights, k=0))
    except IndexError as e:
        return f"IndexError {e}"


def main() -> None:
    random.seed(5)
    print(drawn([1, 2, 3], 4), drawn([1, 1, 1], 0), drawn([1, 1, 1], -2))
    print(drawn([1, 2], 2), drawn([1, 2], 0))
    print(drawn([0, 0, 0], 0), drawn([0, 0, 0], 1))
    print(scaled([0.5, 1.5], 6), scaled([float("inf"), 1.0], 0), scaled([-1.0, 0.5], 0))
    print(nothing([]), random.choices([1, 2], [3, 4], k=0), random.random())


if __name__ == "__main__":
    main()
