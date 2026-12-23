# name-conflict

Two definitions share one name, or a definition takes the name of a builtin, a module constant or a field. CPython would let the later one replace the earlier, so the program would not mean what it says.

## Rejected

```python
main = 3


def main() -> None:
    print(1)


if __name__ == "__main__":
    main()
```

## Accepted

```python
LIMIT = 3


def main() -> None:
    print(LIMIT)


if __name__ == "__main__":
    main()
```
