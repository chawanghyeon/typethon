from dataclasses import dataclass


@dataclass
class Step:
    name: str
    parts: list[int]


def product(left: list[int], right: list[int], modulus: int) -> list[int]:
    return [a * b % modulus for a, b in zip(left, right, strict=True)]


def power(base: list[int], exponent: int, modulus: int) -> list[int]:
    square = base
    made = [1 for _ in base]
    while exponent > 0:
        if exponent % 2 == 1:
            made = product(made, square, modulus)
        square = product(square, square, modulus)
        exponent //= 2
    return made


def longest(items: list[str], rounds: int) -> int:
    held = items
    for i in range(rounds):
        if i % 2 == 0:
            held = [*held, f"{i}"]
        else:
            held = [text + "!" for text in held]
    return sum(len(text) for text in held)


def advance(first: Step, rounds: int) -> str:
    step = first
    for i in range(rounds):
        if i == 2:
            continue
        step = Step(f"{step.name}{i}", [*step.parts, i])
    return f"{step.name} {step.parts}"


def failing(step: Step) -> Step:
    if len(step.parts) > 3:
        raise ValueError(step.name)
    return Step(step.name + ".", [*step.parts, 0])


def until_error(first: Step) -> str:
    step = first
    try:
        while True:
            step = failing(step)
    except ValueError as e:
        return f"{e} after {step.parts}"


def main() -> None:
    base = [2, 3, 5]
    print(power(base, 13, 1000), power(base, 0, 7), base)
    words = ["a", "bc"]
    print(longest(words, 5), longest(words, 0), words)
    start = Step("s", [7])
    print(advance(start, 4), advance(start, 0), start)
    print(until_error(start), start)


if __name__ == "__main__":
    main()
