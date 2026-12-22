class Bad:
    def __len__(self) -> str:
        return "x"

    def __eq__(self, other: int) -> bool:
        return True

    def __lt__(self) -> bool:
        return True


def main() -> None:
    print(len(Bad()))


if __name__ == "__main__":
    main()
