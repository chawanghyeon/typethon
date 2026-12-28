from dataclasses import dataclass


@dataclass
class Tag:
    name: str


@dataclass(eq=False)
class Colored(Tag):
    color: str = "red"


def main() -> None:
    print(Colored("sky", "blue") == Colored("sky", "grey"))


if __name__ == "__main__":
    main()
