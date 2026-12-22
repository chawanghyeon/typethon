from typing import Protocol


class Speaker(Protocol):
    def speak(self) -> str: ...


class Dog(Speaker):
    def bark(self) -> str:
        return "woof"


def main() -> None:
    print(Dog().bark())


if __name__ == "__main__":
    main()
