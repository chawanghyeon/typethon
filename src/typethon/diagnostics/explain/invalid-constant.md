# invalid-constant

A module constant is evaluated once at compile time, as CPython evaluates it on import. It is built from literals, operators, tuples and earlier constants, and evaluating it must not raise. A constant of a class is built the same way, may also be a member of an enum defined above, and is never None. A default value may be any value that names only what is defined above it; one that can change is refused where the function keeps or lends it, because CPython makes it once and every call shares it.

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
