# readonly-parameter

A parameter of a type that can change, such as a list, cannot be given a new value whole: CPython would rebind the name inside the function and leave the caller's list alone, while a parameter that is changed in place is seen by the caller. Assign the new value to another name.

## Rejected

```python
def largest(xs: list[int]) -> int:
    xs = sorted(xs)
    return xs[-1]


def main() -> None:
    print(largest([3, 1, 2]))


if __name__ == "__main__":
    main()
```

## Accepted

```python
def largest(xs: list[int]) -> int:
    ordered = sorted(xs)
    return ordered[-1]


def main() -> None:
    print(largest([3, 1, 2]))


if __name__ == "__main__":
    main()
```
