# invalid-pattern

A `case` pattern must be able to match the subject's type: a literal of the subject's type, a member of its enum, `None` for an optional, `True` or `False` for a bool, a class pattern such as `Point(x=0)` or `int(n)` for an object or a member of a union, or a tuple pattern with as many items as the subject tuple.

## Rejected

```python
def main() -> None:
    n = 3
    match n:
        case "3":
            print("three")
        case _:
            print("other")


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    n = 3
    match n:
        case 3:
            print("three")
        case _:
            print("other")


if __name__ == "__main__":
    main()
```
