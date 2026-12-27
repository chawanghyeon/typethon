import counter
from counter import bump, label, total

label += "!"


def reset() -> None:
    counter.total = 0


def main() -> None:
    bump()
    reset()
    print(total, label)


if __name__ == "__main__":
    main()
