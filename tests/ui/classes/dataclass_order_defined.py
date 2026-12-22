from dataclasses import dataclass


@dataclass(order=True)
class P:
    x: int

    def __lt__(self, other: "P") -> bool:
        return self.x > other.x


def main() -> None:
    print(P(1) < P(2))


if __name__ == "__main__":
    main()
