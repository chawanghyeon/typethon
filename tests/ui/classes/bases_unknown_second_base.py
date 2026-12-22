class Animal:
    def speak(self) -> str:
        return "..."


class Dog(Animal, Missing):
    pass


def main() -> None:
    print(Dog().speak())


if __name__ == "__main__":
    main()
