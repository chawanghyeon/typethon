from typing import Protocol


class Speaker(Protocol):
    def speak(self) -> str: ...


class Dog:
    def speak(self) -> str:
        return "woof"


def make() -> Speaker:
    return Dog()


def main() -> None:
    print(make().speak())


if __name__ == "__main__":
    main()
