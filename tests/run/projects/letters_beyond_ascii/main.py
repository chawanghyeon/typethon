from dataclasses import dataclass

import shapes


@dataclass
class Élan:
    name: str


def main() -> None:
    made = shapes.make(3)
    print(made, Élan("own"), shapes.widest([shapes.make(1), shapes.make(5)]))
    print(type(made).__name__, len(type(made).__name__))


if __name__ == "__main__":
    main()
