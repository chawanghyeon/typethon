def fee(days_late: int) -> str:
    owed = 0
    if days_late > 0:
        owed += days_late * 0.5
    return f"owes {owed}"


def main() -> None:
    print(fee(0))
    print(fee(3))


if __name__ == "__main__":
    main()
