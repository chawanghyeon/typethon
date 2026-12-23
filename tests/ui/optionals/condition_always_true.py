class User:
    def __init__(self, name: str) -> None:
        self.name: str = name


def main() -> None:
    user = User("a")
    if user:
        print(user.name)


if __name__ == "__main__":
    main()
