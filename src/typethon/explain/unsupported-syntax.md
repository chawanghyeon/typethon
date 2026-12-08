# unsupported-syntax

The construct is valid Python that typethon does not compile yet, such as the walrus operator, keyword arguments to a function, `*args`, `finally` or slice assignment. Write it with the constructs typethon supports.

## Rejected

```python
def main() -> None:
    x = (y := 3)
    print(x)


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    y = 3
    x = y
    print(x)


if __name__ == "__main__":
    main()
```
