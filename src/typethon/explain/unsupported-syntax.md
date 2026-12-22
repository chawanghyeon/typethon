# unsupported-syntax

The construct is valid Python that typethon does not compile, such as `finally`, `global` or `**kwargs`. Write it with the constructs typethon supports.

## Rejected

```python
def main() -> None:
    try:
        print("work")
    finally:
        print("done")


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    print("work")
    print("done")


if __name__ == "__main__":
    main()
```
