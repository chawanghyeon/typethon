# invalid-return-type

A function returns a value of another type than its annotation says, returns a value from a function annotated `-> None`, or can reach its end without returning. A call of a function annotated `-> NoReturn`, such as a helper that prints a message and exits, ends the path, so nothing needs to follow it; a function annotated `-> NoReturn` that returns or reaches its end is rejected with this code too.

## Rejected

```python
def f() -> int:
    return "a"


def main() -> None:
    print(f())


if __name__ == "__main__":
    main()
```

## Accepted

```python
def f() -> int:
    return 1


def main() -> None:
    print(f())


if __name__ == "__main__":
    main()
```
