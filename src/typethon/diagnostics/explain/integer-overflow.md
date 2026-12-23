# integer-overflow

An integer literal or a constant's value does not fit in 64 bits. CPython's `int` has no limit, but typethon's `int` is a 64-bit integer, and a result that leaves that range would print something else than CPython.

## Rejected

```python
K = 1 << 70


def main() -> None:
    print(K)


if __name__ == "__main__":
    main()
```

## Accepted

```python
K = 1 << 60


def main() -> None:
    print(K)


if __name__ == "__main__":
    main()
```
