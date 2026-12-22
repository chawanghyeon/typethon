from dataclasses import dataclass


@dataclass
class Cart:
    items: list[str] = field(default_factory=list)


def main() -> None:
    print(Cart())


if __name__ == "__main__":
    main()
