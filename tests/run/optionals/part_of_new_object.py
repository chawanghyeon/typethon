from typing import Any


class Pet:
    def __init__(self, label: str) -> None:
        self.label: str = label
        self.tags: list[str] = [label]
        self.friend: Pet | None = None


def pets() -> list[Pet]:
    return [Pet("x" * 20), Pet("y" * 20)]


def groups() -> dict[str, dict[str, list[str]]]:
    return {"g": {"h": ["i" * 20]}}


def either(x: list[str] | dict[str, list[str]] | None) -> None:
    if x is None:
        print("none")
    elif isinstance(x, list):
        print("list", x)
    else:
        print("dict", x)


def pet(x: Pet | str | None) -> None:
    if x is None:
        print("none")
    elif isinstance(x, str):
        print("text", x)
    else:
        print("pet", x.label)


def loose(x: Any) -> None:
    print("any", x)


def main() -> None:
    either(groups()["g"])
    either(groups()["g"]["h"])
    either(pets()[0].tags)
    pet(pets()[1])
    pet(pets()[1].label)
    loose(pets()[0].tags)
    loose(groups()["g"]["h"][0])
    either([*pets()[0].tags])
    kept: list[str] | None = pets()[0].tags.copy()
    print(kept)
    flag = len(pets()) > 1
    pet(pets()[0] if flag else pets()[1])
    pet(pets()[0].label if flag else None)
    either(pets()[0].tags if flag else groups()["g"]["h"])
    held = pets()
    pet(held[0] if flag else pets()[1])


if __name__ == "__main__":
    main()
