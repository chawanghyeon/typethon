COUNT = 0


class Job:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.announce(name)
        self.number: int = COUNT

    def announce(self, name: str) -> None:
        global COUNT
        COUNT += 1
        print("new job", name)


def main() -> None:
    print(Job("copy").number, Job("sort").number)


if __name__ == "__main__":
    main()
