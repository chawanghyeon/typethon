__all__ = ("report", "render", "shown")


def report(rows: list[int]) -> str:
    return ", ".join(str(row) for row in rows)


def main() -> None:
    print(report([1, 2]))


if __name__ == "__main__":
    main()
