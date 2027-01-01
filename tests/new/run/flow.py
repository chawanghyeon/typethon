LIMIT = 5
STEP: float = 0.5
seen = 0
label = "none"


def note(name: str, *, by: int = 1) -> int:
    global seen, label
    seen += by
    label = name
    return seen


def is_even(n: int) -> bool:
    return True if n == 0 else is_odd(n - 1)


def is_odd(n: int) -> bool:
    return False if n == 0 else is_even(n - 1)


def collatz(n: int) -> int:
    steps = 0
    while n != 1:
        n = n // 2 if n % 2 == 0 else 3 * n + 1
        steps += 1
    return steps


def first(limit: int) -> int:
    for i in range(limit):
        for j in range(i, limit):
            if i * j == 42:
                return i * 100 + j
            if j > 9:
                break
        else:
            print("inner", i)
    return -1


def grade(score: float) -> str:
    if score >= 90:
        return "A"
    elif score >= 80:
        return "B"
    else:
        return "C"


def shout(text: str = "hey", times: int = 2, /, end: str = "!") -> None:
    for _ in range(times):
        print(text, end=end)
    print()


def chosen(a: int, b: int, c: int) -> str:
    if a < b < c or (a == b and not b == c):
        return "yes"
    return "no"


def main() -> None:
    print(note("one"), note("two", by=3), seen, label)
    print(is_even(10), is_odd(7), collatz(27))
    print(first(3), first(12))
    print(grade(95.0), grade(80.5), grade(3.0))
    shout()
    shout("ho", 3, end="?")
    print(chosen(1, 2, 3), chosen(2, 2, 3), chosen(3, 2, 1), chosen(2, 2, 2))
    x = 10
    while x:
        x -= 3
        if x < 0:
            break
    else:
        print("never")
    print(x, LIMIT * STEP, "a" == "a", "a" != "b")
    total = 0
    for i in range(10, 0, -2):
        total += i
    i = 100
    print(total, i, sep="-", end=".\n")
    print("한글", "tab\there", "quote\"s", "", "end")
    print()


if __name__ == "__main__":
    main()
