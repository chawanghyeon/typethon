def make_numbers(n: int, seed: int) -> list[int]:
    numbers: list[int] = []
    for _ in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        numbers.append(seed)
    return numbers


def make_names(n: int, seed: int) -> list[str]:
    stems = ["Alpha", "beta", "Gamma", "delta", "Epsilon", "zeta", "Eta"]
    names: list[str] = []
    for _ in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        names.append(f"{stems[seed % len(stems)]}{seed // 7 % 1000003}")
    return names


def number_check(numbers: list[int]) -> int:
    check = 0
    for number in numbers:
        check = (check * 31 + number) % 1000000007
    return check


def name_check(names: list[str]) -> int:
    check = 0
    for name in names:
        check = (check * 31 + len(name)) % 1000000007
    return check


def main() -> None:
    n_items = 10000
    numbers = make_numbers(n_items, 42)
    numbers.sort(key=lambda number: number % 100000)
    print(numbers[0], numbers[-1], number_check(numbers))
    by_thousands = sorted(numbers, key=lambda number: number // 1000, reverse=True)
    print(by_thousands[0], by_thousands[-1], number_check(by_thousands))
    names = make_names(n_items, 7)
    names.sort(key=lambda name: name.lower())
    print(names[0], names[n_items // 2], names[-1], name_check(names))
    by_length = sorted(names, key=len, reverse=True)
    print(by_length[0], by_length[n_items // 2], by_length[-1], name_check(by_length))


if __name__ == "__main__":
    main()
