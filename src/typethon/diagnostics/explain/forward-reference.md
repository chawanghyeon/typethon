# forward-reference

CPython 3.11 evaluates the annotations of a signature when it runs the `def`, and that of a field when it runs the class body. So an annotation that names a class, a `NewType` or an alias defined further down raises `NameError`, as does `Token.Kind` inside the class `Token`, which has no name until its body ends. In a class with a method named `list` or `date`, `list[str]` and `date | None` below it read that method and raise `TypeError`. Before CPython 3.14 a field that has a value is stored before its annotation is evaluated, so `date: date | None = None` reads `None | None` and raises `TypeError` too. `from __future__ import annotations` keeps annotations as text, as PEP 563 describes.

## Rejected

```python
from dataclasses import dataclass


def make() -> P:
    return P(1)


@dataclass
class P:
    x: int


def main() -> None:
    print(make().x)


if __name__ == "__main__":
    main()
```

## Accepted

```python
from __future__ import annotations

from dataclasses import dataclass


def make() -> P:
    return P(1)


@dataclass
class P:
    x: int


def main() -> None:
    print(make().x)


if __name__ == "__main__":
    main()
```
