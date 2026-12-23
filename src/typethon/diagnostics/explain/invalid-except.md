# invalid-except

`except` names an exception class or a tuple of them, and the caught exception can only be printed, passed to `str()`, put in an f-string or raised again.

## Rejected

```python
def main() -> None:
    try:
        print([1][2])
    except:
        print("missing")


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    try:
        print([1][2])
    except IndexError:
        print("missing")


if __name__ == "__main__":
    main()
```
