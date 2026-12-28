from dataclasses import dataclass


@dataclass
class Key:
    name: str


class Loose(Key):  # noqa: PLW1641
    def __eq__(self, other: Key) -> bool:  # type: ignore
        return self.name.lower() == other.name.lower()


def same(a: Key, b: Key) -> bool:
    return a == b


def alike(a: list[Key], b: list[Key]) -> bool:
    return a == b


def main() -> None:
    print(same(Key("a"), Loose("A")), same(Loose("A"), Key("a")))
    print(alike([Key("a")], [Loose("A")]), Loose("a") == Loose("A"), Key("a") == Key("A"))


if __name__ == "__main__":
    main()
