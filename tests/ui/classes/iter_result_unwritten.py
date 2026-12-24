class Rows:
    def __init__(self) -> None:
        self.rows: list[str] = ["a"]

    def __iter__(self):
        return iter(self.rows)


def main() -> None:
    for row in Rows():
        print(row)


if __name__ == "__main__":
    main()
