def clamp(value: int, low: int, /, high: int) -> int:
    return max(low, min(high, value))


def main() -> None:
    print(clamp(1, low=0, high=3))


if __name__ == "__main__":
    main()
