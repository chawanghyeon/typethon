# invalid-class-definition

A class is a `@dataclass` of annotated fields and methods, or a class whose `__init__` assigns its fields, either of which gives it the constructor CPython calls, or takes the constructor of the one class it names as its base; an exception class names one exception base and holds only `pass`.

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
