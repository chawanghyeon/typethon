from dataclasses import dataclass, replace


@dataclass
class P:
    x: int


def main() -> None:
    p = P(1)
    print(replace(p, y=2))


if __name__ == "__main__":
    main()
