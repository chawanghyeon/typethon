from typing import Literal

Mode = Literal["fast", "slow"]


def main() -> None:
    known: frozenset[Mode] = frozenset({"fast", "slow"})
    print("fast" in known)


if __name__ == "__main__":
    main()
