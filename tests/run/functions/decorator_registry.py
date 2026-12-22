from collections.abc import Callable

COMMANDS: dict[str, Callable[[str], str]] = {}
HANDLERS: list[Callable[[int], int]] = []
SEEN: list[str] = []


def register(func: Callable[[int], int]) -> Callable[[int], int]:
    HANDLERS.append(func)
    return func


def command(name: str) -> Callable[[Callable[[str], str]], Callable[[str], str]]:
    def deco(func: Callable[[str], str]) -> Callable[[str], str]:
        COMMANDS[name] = func
        return func

    return deco


def remember(func: Callable[[str], str]) -> Callable[[str], str]:
    SEEN.append(func.__name__)  # type: ignore
    COMMANDS[func.__name__] = func  # type: ignore
    return func


@register
def double(x: int) -> int:
    return x * 2


@register
def square(x: int) -> int:
    return x * x


@command("shout")
def shout(text: str) -> str:
    return text.upper() + "!"


@command("echo")
@remember
def echo(text: str) -> str:
    return text + " " + text


@remember
def trim(text: str) -> str:
    return text.strip()


def main() -> None:
    print(double(4), square(5), [h(3) for h in HANDLERS])
    print(sorted(COMMANDS), SEEN)
    print(COMMANDS["shout"]("hi"), COMMANDS["echo"]("ab"), COMMANDS["trim"]("  x "))


if __name__ == "__main__":
    main()
