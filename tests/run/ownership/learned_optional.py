from dataclasses import dataclass


@dataclass
class User:
    name: str
    age: int


def oldest(users: list[User]) -> str:
    best = None
    for u in users:
        if best is None or u.age > best.age:
            best = u
    if best is None:
        return "nobody"
    return best.name


def longest(words: list[str]) -> str:
    found = None
    for w in words:
        if found is None or len(w) > len(found):
            found = w
    return found if found is not None else ""


def first_even(numbers: list[int]) -> int:
    hit = None
    for n in numbers:
        if n % 2 == 0:
            hit = n
            break
    if hit is None:
        return -1
    return hit


def main() -> None:
    print(oldest([User("a", 3), User("b", 9), User("c", 5)]), oldest([]))
    print(longest(["aa", "bbbb", "c"]), repr(longest([])))
    print(first_even([1, 3, 4, 6]), first_even([1]))


if __name__ == "__main__":
    main()
