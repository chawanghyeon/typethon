def widest(columns: list[float], least: int) -> str:
    best = max(least, max(columns))
    return f"widest {best}"


def main() -> None:
    print(widest([1.5, 2.5], 3))
    print(widest([1.5, 4.5], 3))
    print(min(2, 2.5), max(7, 0.5))


if __name__ == "__main__":
    main()
