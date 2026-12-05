from dataclasses import dataclass


@dataclass
class C:
    n: int

    def n(self) -> int:
        return 1


def main() -> None:
    pass


if __name__ == "__main__":
    main()
