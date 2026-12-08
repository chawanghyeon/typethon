# unresolved-reference

The name is not defined where it is used: a typo, a comprehension variable used after the comprehension, or a caught exception used outside its `except` block, where CPython has deleted it.

## Rejected

```python
def main() -> None:
    print(y)


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    y = 1
    print(y)


if __name__ == "__main__":
    main()
```
