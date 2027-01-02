class Guard:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        print("del", self.name)


def main() -> None:
    for start in (1, 2):
        try:
            print(len([Guard(str(12 // i)) for i in range(start, -1, -1)]))
        except ZeroDivisionError as err:
            print("caught", err)
        print("next")


if __name__ == "__main__":
    main()
