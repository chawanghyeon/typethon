# invalid-constant

A module constant is evaluated once at compile time, as CPython evaluates it on import. It is built from literals, operators, tuples and earlier constants, it is never None, and evaluating it must not raise.

## Rejected

```python
X = 1 // 0


def main() -> None:
    print(X)


if __name__ == "__main__":
    main()
```

## Accepted

```python
X = 1 // 1


def main() -> None:
    print(X)


if __name__ == "__main__":
    main()
```
