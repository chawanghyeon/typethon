from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    Names = list[str]

    class Held:
        pass

    print("never")


def held(names: Names) -> list[str]:
    made = Names(names)
    return made


def main() -> None:
    print(held(["a"]), Held())


if __name__ == "__main__":
    main()
