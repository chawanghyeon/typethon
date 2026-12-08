from dataclasses import dataclass


@dataclass
class Node:
    value: int
    next: Node | None = None


def main() -> None:
    print(Node(1).value)


if __name__ == "__main__":
    main()
