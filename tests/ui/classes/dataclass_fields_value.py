from dataclasses import dataclass, fields


@dataclass
class P:
    x: int


def main() -> None:
    p = P(1)
    for f in fields(p):
        print(f.type)


if __name__ == "__main__":
    main()
