# invalid-arguments

The call passes too many or too few arguments, a keyword the function does not take, or a keyword twice.

## Rejected

```python
def main() -> None:
    print("a b".split(" ", 1, 2))


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    print("a b".split(" ", 1))


if __name__ == "__main__":
    main()
```
