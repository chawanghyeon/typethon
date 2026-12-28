# implicit-truthiness

A condition tests a value that can be false: a bool, a number, a text or container that can be empty, an object with `__bool__` or `__len__`, or a value that may be None. An object of any other class is always true, so a test of it hides a mistake, often a missing call or comparison. `check --fix` takes such a test out, with the branch that never runs. An enum that is also an `int` or a `str` is false for its member `0` or `""`, which the test does not name: write `level != Level.OFF`, or `level not in (None, Level.OFF)` where it may be None, as `check --fix` does.

## Rejected

```python
class User:
    def __init__(self, active: bool) -> None:
        self.active: bool = active


def main() -> None:
    user = User(False)
    if user:
        print("active")


if __name__ == "__main__":
    main()
```

## Accepted

```python
class User:
    def __init__(self, active: bool) -> None:
        self.active: bool = active


def main() -> None:
    user = User(False)
    if user.active:
        print("active")


if __name__ == "__main__":
    main()
```
