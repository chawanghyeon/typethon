from dataclasses import asdict, dataclass


@dataclass
class Note:
    name: str
    tags: set[str]


def main() -> None:
    print(asdict(Note("a", {"x"})))


if __name__ == "__main__":
    main()
