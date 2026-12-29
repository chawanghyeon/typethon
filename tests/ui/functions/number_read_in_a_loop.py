import sys


def positive(lines: list[str]) -> float:
    at = 0
    while True:
        amount = lines[at]
        at += 1
        try:
            amount = float(amount)
            if amount <= 0:
                print("not positive", amount)
                continue
            break
        except ValueError:
            print("not a number")
    print("read", amount)
    return amount * 2


def counted(lines: list[str]) -> int:
    total = 0
    for line in lines:
        count = line.strip()
        try:
            count = int(count)
        except ValueError:
            print(f"skipped {count!r}")
            continue
        total += count
    return total


def read_in_the_handler(lines: list[str]) -> int:
    total = 0
    for line in lines:
        count = line.strip()
        try:
            count = int(count)
            total += 10 // count
        except ZeroDivisionError:
            print("zero", count)
    return total


def left_by_another_way(lines: list[str]) -> None:
    at = 0
    while True:
        size = lines[at]
        at += 1
        if size == "end":
            break
        try:
            size = int(size)
            break
        except ValueError:
            print("again")
    print("left with", size)


def main() -> None:
    print(positive(["x", "-1", "2.5"]))
    print(counted(["1", "a", "2"]))
    print(read_in_the_handler(["5", "0"]))
    left_by_another_way(["x", "end"])
    print(len(sys.argv))


if __name__ == "__main__":
    main()
