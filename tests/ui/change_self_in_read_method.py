from dataclasses import dataclass


@dataclass
class C:
    n: int

    def bump(self) -> None:
        self.n += 1


def main() -> None:
    pass


if __name__ == "__main__":
    main()
