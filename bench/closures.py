from collections.abc import Callable

from typethon import own


def add(amount: int) -> Callable[[int], int]:
    return lambda x: x + amount


def scale(factor: int, modulus: int) -> Callable[[int], int]:
    def scaled(x: int) -> int:
        return x * factor % modulus

    return scaled


def compose(first: own[Callable[[int], int]], second: own[Callable[[int], int]]) -> Callable[[int], int]:
    return lambda x: second(first(x))


def every_other(step: own[Callable[[int], int]]) -> Callable[[int], int]:
    calls = 0

    def alternate(x: int) -> int:
        nonlocal calls
        calls += 1
        return step(x) if calls % 2 == 0 else x

    return alternate


def twice(f: Callable[[int], int], x: int) -> int:
    return f(f(x))


def make_stages(count: int, seed: int) -> list[Callable[[int], int]]:
    stages: list[Callable[[int], int]] = []
    for i in range(count):
        seed = (seed * 1103515245 + 12345) % 2147483648
        amount = seed % 1000 + 1
        if i % 4 == 0:
            stages.append(add(amount))
        elif i % 4 == 1:
            stages.append(scale(amount, 1000003))
        elif i % 4 == 2:
            stages.append(compose(add(amount), scale(amount, 10007)))
        else:
            stages.append(every_other(add(amount)))
    return stages


def run_pipeline(stages: list[Callable[[int], int]], n: int) -> tuple[int, int]:
    total = 0
    largest = 0
    for i in range(n):
        x = i
        for stage in stages:
            x = stage(x)
        total = (total + twice(add(x % 10), i)) % 1000000007
        largest = max(largest, x)
    return total, largest


def main() -> None:
    n_values = 20000
    stages = make_stages(12, 42)
    total, largest = run_pipeline(stages, n_values)
    print(len(stages), total, largest)


if __name__ == "__main__":
    main()
