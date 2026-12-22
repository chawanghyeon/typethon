from typing import Protocol


class Speaker(Protocol):
    def speak(self) -> str: ...


class Dog:
    def speak(self) -> str:
        return "woof"


def greet(all: list[Speaker]) -> str:
    return all[0].speak()


def main() -> None:
    print(greet([Dog()]))


if __name__ == "__main__":
    main()
