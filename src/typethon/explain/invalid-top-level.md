# invalid-top-level

The top level holds definitions, imports, module constants and module values, `__all__`, the main guard and statements that CPython runs when it loads the module (`if`, `for`, `while`, `with`, `try`, `match`, a call, `assert`, `raise`, `del`, an augmented assignment, and `xs[k] = v` or `obj.f = v`). A tuple or chained assignment names no module value, so it is rejected.

## Rejected

```python
a, b = 1, 2


def main() -> None:
    pass


if __name__ == "__main__":
    main()
```

## Accepted

```python
A = 1
B = 2


def main() -> None:
    print(A + B)


if __name__ == "__main__":
    main()
```
