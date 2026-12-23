# invalid-key-type

A dict key or set item is an int, str, bool or a tuple of them, the types whose hash and equality typethon computes as CPython does; a list key could change after it is stored, which CPython forbids too.

## Rejected

```python
def main() -> None:
    d: dict[float, int] = {}
    print(d)


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    d: dict[int, int] = {}
    print(d)


if __name__ == "__main__":
    main()
```
