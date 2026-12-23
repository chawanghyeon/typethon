from typing import Protocol


class Speaker(Protocol):
    name: str

    def speak(self) -> str: ...


class Mute:
    def __init__(self) -> None:
        self.name: str = "mute"


class Loud:
    def __init__(self) -> None:
        self.name: str = "loud"

    def speak(self) -> int:
        return 1


def greet(s: Speaker) -> str:
    return s.speak()


def main() -> None:
    print(greet(Mute()), greet(Loud()))


if __name__ == "__main__":
    main()
