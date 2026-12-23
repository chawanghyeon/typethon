from dataclasses import dataclass


@dataclass
class Node:
    n: int


def main() -> None:
    p = Node(1)
    p.n += (p := Node(5)).n
    print(p)


if __name__ == "__main__":
    main()
