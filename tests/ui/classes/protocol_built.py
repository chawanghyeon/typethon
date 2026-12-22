from typing import Protocol


class Speaker(Protocol):
    def speak(self) -> str: ...


def main() -> None:
    print(Speaker().speak())


if __name__ == "__main__":
    main()
