from dataclasses import dataclass


@dataclass
class P:
    x: int

    @property
    def double(self) -> int:
        return self.x * 2


def main() -> None:
    p = P(1)
    p.double = 3
    print(p)


if __name__ == "__main__":
    main()
