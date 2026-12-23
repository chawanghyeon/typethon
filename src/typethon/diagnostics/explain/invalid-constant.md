# invalid-constant

A module constant is evaluated once at compile time, as CPython evaluates it on import. It is built from literals, operators, tuples and earlier constants, and evaluating it must not raise. A default value and a constant of a class are built the same way and may also be a member of an enum defined above, and a constant of a class is never None.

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
