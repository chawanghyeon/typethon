# invalid-copy

`.copy()` is called on a value that has no such method in CPython, or on an int, float or bool, which are copied whenever they are assigned.

## Rejected

```python
def main() -> None:
    x = 1
    y = x.copy()
    print(y)


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    x = 1
    y = x
    print(y)


if __name__ == "__main__":
    main()
```
