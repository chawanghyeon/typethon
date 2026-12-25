from dataclasses import dataclass
from typing import Any


@dataclass
class Settings:
    name: str
    size: int


DEFAULT = Settings("default", 1)


def shown(settings: Settings, plain: bool) -> str:
    if plain:
        settings = Settings("plain", 0)
    return f"{settings.name} {settings.size}"


def read(value: Any) -> str:
    if isinstance(value, str):
        value = {"text": value}
    return f"{value['text']}"


def main() -> None:
    print(shown(DEFAULT, True), shown(DEFAULT, False))
    print(read("a"), read({"text": "b"}))


if __name__ == "__main__":
    main()
