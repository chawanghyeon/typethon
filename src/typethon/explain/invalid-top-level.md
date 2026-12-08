# invalid-top-level

Only definitions, imports, module constants, `__all__` and the main guard may appear at the top level, because CPython would run any other statement on import, before `main`, while the compiled program runs only `main`.

## Rejected

```python
print(1)


def main() -> None:
    pass


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    print(1)


if __name__ == "__main__":
    main()
```
