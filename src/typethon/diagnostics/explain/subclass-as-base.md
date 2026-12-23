# subclass-as-base

An object stands in for its base class only when it has each of the base's fields at the same type and each method a call on the base reaches takes and returns the same types, as a Rust type coerces to `dyn Trait` only when it implements every method of the trait; a value whose type is the exact class, such as `Self`, takes no subclass object.

## Rejected

```python
class Shape:
    def __init__(self, name: str) -> None:
        self.name: str = name


class Blank(Shape):
    def __init__(self) -> None:
        self.size: int = 0


def show(s: Shape) -> str:
    return s.name


def main() -> None:
    print(show(Blank()))


if __name__ == "__main__":
    main()
```

## Accepted

```python
class Shape:
    def __init__(self, name: str) -> None:
        self.name: str = name


class Blank(Shape):
    def __init__(self) -> None:
        super().__init__("blank")
        self.size: int = 0


def show(s: Shape) -> str:
    return s.name


def main() -> None:
    print(show(Blank()))


if __name__ == "__main__":
    main()
```
