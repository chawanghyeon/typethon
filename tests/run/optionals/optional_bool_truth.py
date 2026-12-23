from dataclasses import dataclass

from typethon import inout


@dataclass
class User:
    name: str
    disabled: bool | None = None


def state(u: User) -> str:
    word = u.name + (" inactive" if u.disabled else " active")
    if not u.disabled:
        word += "!"
    return word


def countdown(flags: inout[list[bool | None]]) -> int:
    n = 0
    while flags and flags[-1]:
        flags.pop()
        n += 1
    return n


def main() -> None:
    flags: list[bool | None] = [True, False, None]
    for flag in flags:
        x = flag
        print(flag, "t" if x else "f", "n" if not x else "y", x is not None and x, x is None or x)
        print(state(User("ann " + str(flag), flag)))
    print(countdown([None, False, True, True]))


if __name__ == "__main__":
    main()
