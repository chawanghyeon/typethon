# invalid-assignment

The value's type differs from the variable's, or the target cannot change: a variable keeps the type it started with, and a str or a tuple cannot be changed in place.

## Rejected

```python
def main() -> None:
    x = 1
    x = "a"
    print(x)


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    x = 1
    y = "a"
    print(x, y)


if __name__ == "__main__":
    main()
```
