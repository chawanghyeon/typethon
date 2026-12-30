def made(n: int) -> list[list[int]]:
    return [[k] for k in range(n)]


def main() -> None:
    kept = made(3)
    for n in range(2):
        other = made(n + 4)
        kept = other
    print(kept[0])


if __name__ == "__main__":
    main()
