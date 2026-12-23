# forward-reference

CPython 3.11 evaluates a signature's annotations when it runs the `def`, so an annotation that names a class defined further down raises `NameError`. `from __future__ import annotations` keeps annotations as text, as PEP 563 describes.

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
