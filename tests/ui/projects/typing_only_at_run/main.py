from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from util import Thing


def main() -> None:
    print(Thing(1))


if __name__ == "__main__":
    main()
