# invalid-top-level

The top level holds definitions, imports, module constants and module values, `__all__`, the main guard and statements that CPython runs when it loads the module (`if`, `for`, `while`, `with`, `try`, `match`, a call, `assert`, `raise`, `del`, an augmented assignment, and `xs[k] = v` or `obj.f = v`). A name without a value holds nothing when the module has loaded, so it is rejected. So is a name in `__all__` that the module does not define or, in an extension module, that Python cannot take.

## Rejected

```python
total: int


def main() -> None:
    pass


if __name__ == "__main__":
    main()
```

## Accepted

```python
total: int = 3


def main() -> None:
    print(total)


if __name__ == "__main__":
    main()
```
