from dataclasses import dataclass


@dataclass
class P:
    x: int

    def double(self) -> int:
        return self.x * 2


def main() -> None:
    print(P.double())


if __name__ == "__main__":
    main()
