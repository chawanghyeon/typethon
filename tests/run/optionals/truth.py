from dataclasses import dataclass
from enum import Enum, StrEnum


class Color(StrEnum):
    RED = "red"
    BLUE = "blue"


class Side(Enum):
    LEFT = 0
    RIGHT = 1


@dataclass
class User:
    name: str
    nick: str | None = None
    age: int | None = None


def shown(name: str | None, tax: float | None, tags: list[str] | None) -> str:
    label = name or "anon"
    total = 1.5 + (tax or 0.25)
    count = len(tags or [])
    return f"{label} {total} {count}"


def found(name: str) -> User | None:
    print("look", name)
    return User(name) if name else None


def nick(user: User) -> str:
    return user.nick or user.name or "none"


def describe(n: int, x: float | None, color: Color | None, side: Side | None) -> str:
    parts: list[str] = []
    if n:
        parts.append("n")
    if x:
        parts.append(f"x {x + 1.0}")
    if color:
        parts.append(color.value)
    if side:
        parts.append(side.name)
    if not n and not x:
        parts.append("neither")
    if n and x and x > 2.0:
        parts.append("both")
    return " ".join(parts) or "empty"


def main() -> None:
    print(shown(None, None, None), shown("", 0.0, []), shown("ann", 2.0, ["a", "b"]))
    print(describe(0, None, None, None))
    print(describe(1, 0.0, Color.RED, Side.LEFT))
    print(describe(2, 3.0, Color.BLUE, Side.RIGHT))
    print(describe(3, None, None, None))
    user = found("bo") or User("other")
    print(user.name, nick(user), nick(User("", "nn")), nick(User("")))
    missing = found("") or User("other", "o")
    print(missing.name, nick(missing))
    if user.age:
        print("aged", user.age + 1)
    first: str | None = None
    second: str | None = "two"
    print(first or second, second or first, first or None)
    word = first or second or "three"
    print(word, len(word))
    n = 5
    while n:
        n -= 1
    print(n, bool(n), [i for i in range(4) if i % 2])
    flag = False
    other = flag or n == 0
    print(other, flag or not other)
    print(1 if n else 2, "yes" if "x" * n else "no")


if __name__ == "__main__":
    main()
