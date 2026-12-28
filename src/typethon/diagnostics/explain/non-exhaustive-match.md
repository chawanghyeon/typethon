# non-exhaustive-match

Every value of the subject must reach a `case`, as in Rust: list the missing enum members, `None`, `True` or `False`, or end with `case _:`. The fix adds each missing case with `pass`, as Python goes on after the `match`, or with `raise NotImplementedError` where the function would then end without its result. A case with a guard covers nothing, because its guard may be false.

## Rejected

```python
from enum import Enum


class Light(Enum):
    RED = 1
    GREEN = 2


def go(light: Light) -> bool:
    match light:
        case Light.GREEN:
            return True


def main() -> None:
    print(go(Light.RED))


if __name__ == "__main__":
    main()
```

## Accepted

```python
from enum import Enum


class Light(Enum):
    RED = 1
    GREEN = 2


def go(light: Light) -> bool:
    match light:
        case Light.GREEN:
            return True
        case Light.RED:
            return False


def main() -> None:
    print(go(Light.RED))


if __name__ == "__main__":
    main()
```
