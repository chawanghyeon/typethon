def looped(step: int) -> int:
    total = 0
    for i in range(0, 6, step):
        total += i
    return total


def tried(step: int) -> None:
    try:
        print(looped(step))
    except ValueError as e:
        print("looped", e)
    try:
        print([i * 2 for i in range(0, 6, step)])
    except ValueError as e:
        print("listed", e)
    try:
        print([f"{a}{b}" for a, b in zip("abc", range(5, 0, step), strict=False)])
    except ValueError as e:
        print("zipped", e)
    try:
        print([k * i for k, i in enumerate(range(3, 9, step))], list(range(0, 4, step)))
    except ValueError as e:
        print("numbered", e)
    try:
        print(3 in range(0, 6, step))
    except ValueError as e:
        print("inside", e)


def main() -> None:
    for step in [2, 0, -1]:
        tried(step)


if __name__ == "__main__":
    main()
