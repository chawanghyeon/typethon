import functools
from collections.abc import Callable
from typing import ParamSpec

P = ParamSpec("P")
HANDLERS: dict[str, Callable[[str], str]] = {}


def note(text: str) -> str:
    print("made", text)
    return text


def around(mark: str, end: str) -> Callable[[Callable[P, str]], Callable[P, str]]:
    def decorator(func: Callable[P, str]) -> Callable[P, str]:
        @functools.wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> str:
            return mark + func(*args, **kwargs) + end

        return wrapper

    return decorator


def route(path: str) -> Callable[[Callable[[str], str]], Callable[[str], str]]:
    def decorator(func: Callable[[str], str]) -> Callable[[str], str]:
        HANDLERS[path] = func
        return func

    return decorator


@around(note("*"), note("+"))
@around(end=note("-"), mark=note("="))
def label(name: str) -> str:
    return name


@route(note("/a"))
@route(note("/b"))
def page(name: str) -> str:
    return f"page {name}"


def main() -> None:
    print(label("x"))
    print(label(name="y"))
    print(list(HANDLERS), HANDLERS["/a"]("z"))


if __name__ == "__main__":
    main()
