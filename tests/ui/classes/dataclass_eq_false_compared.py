from dataclasses import dataclass


@dataclass(eq=False)
class Handle:
    name: str


def main() -> None:
    a = Handle("a")
    b = Handle("a")
    print(a == b)


if __name__ == "__main__":
    main()
