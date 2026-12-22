from typing import Literal


def rank(mode: Literal["fast", "slow", "idle"]) -> int:
    match mode:
        case "fast":
            return 1
        case "slow":
            return 2


def main() -> None:
    print(rank("fast"))


if __name__ == "__main__":
    main()
