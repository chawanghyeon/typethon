from dataclasses import dataclass


@dataclass
class P:
    x: int
def main() -> None:
    p = P(1)
    print(p.y)


if __name__ == "__main__":
    main()
