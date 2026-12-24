from typing import Protocol


class Speaker(Protocol):
    def speak(self) -> str: ...


class Animal:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def speak(self) -> str:
        return self.name


class Parrot(Animal):
    def speak(self) -> int:
        return 1


def main() -> None:
    animals: list[Animal] = [Parrot("polly")]
    speakers: list[Speaker] = []
    speakers.append(animals.pop())
    print(len(speakers))


if __name__ == "__main__":
    main()
