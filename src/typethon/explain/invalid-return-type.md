# invalid-return-type

A function returns a value of another type than its annotation says, returns a value from a function annotated `-> None`, or can reach its end without returning.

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
