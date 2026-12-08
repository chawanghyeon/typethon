# subclass-as-base

A subclass takes its base's fields and methods, and each method is compiled again for the subclass, as Rust compiles a trait's default methods for each type that implements it; an object of the subclass holds the subclass's own fields, so it is not passed where its base is expected.

## Rejected

```python
class Animal:
    def __init__(self, name: str) -> None:
        self.name = name


class Dog(Animal):
    def bark(self) -> str:
        return self.name + " barks"


def greet(a: Animal) -> str:
    return "hi " + a.name


def main() -> None:
    print(greet(Dog("rex")))


if __name__ == "__main__":
    main()
```

## Accepted

```python
class Animal:
    def __init__(self, name: str) -> None:
        self.name = name

    def greet(self) -> str:
        return "hi " + self.name


class Dog(Animal):
    def bark(self) -> str:
        return self.name + " barks"


def main() -> None:
    print(Dog("rex").greet())


if __name__ == "__main__":
    main()
```
