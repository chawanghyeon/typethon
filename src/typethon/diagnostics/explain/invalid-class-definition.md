# invalid-class-definition

A class that annotates fields is a `@dataclass`, or has an `__init__` that assigns them, its own or that of a base, because CPython builds its objects only through such a constructor. The code also names a class, enum, exception or model whose bases, decorators, options or special methods typethon does not take, and one that CPython refuses to define; the message says which.

## Rejected

```python
class P:
    x: int


def main() -> None:
    print(P(1).x)


if __name__ == "__main__":
    main()
```

## Accepted

```python
from dataclasses import dataclass


@dataclass
class P:
    x: int


def main() -> None:
    print(P(1).x)


if __name__ == "__main__":
    main()
```
