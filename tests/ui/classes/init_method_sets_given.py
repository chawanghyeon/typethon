from typing import Self

from typethon import inout


class Wrapper:
    def __init__(self, user: str, tries: int) -> None:
        self.set_credentials(user, tries)
        self.token: str | None = None

    def set_credentials(self: inout[Self], user: str, tries: int) -> None:
        self.user = user
        self.tries = tries


def main() -> None:
    w = Wrapper("a", 2)
    print(w.user, w.tries, w.token)


if __name__ == "__main__":
    main()
