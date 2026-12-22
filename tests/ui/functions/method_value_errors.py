from collections.abc import Callable


class Bot:
    def __init__(self) -> None:
        self.handlers: dict[str, Callable[[str], str]] = {}

    def on_a(self, text: str) -> str:
        return text + "a"

    def install(self) -> None:
        self.handlers["a"] = self.on_a


def no_object() -> None:
    f: Callable[[], str] = str.upper
    print(f())


def wrong_types() -> None:
    size: Callable[[int], int] = len
    print(size(3))


def not_a_value(bot: Bot) -> None:
    f = bot.on_a
    print(f("x"))


def main() -> None:
    bot = Bot()
    bot.install()
    no_object()
    wrong_types()
    not_a_value(bot)


if __name__ == "__main__":
    main()
