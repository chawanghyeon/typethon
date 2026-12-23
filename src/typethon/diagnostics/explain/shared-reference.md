# shared-reference

In CPython the expression would make two places hold the same list, so a change through one shows through the other; typethon gives each place its own value, so it asks for the copy that makes CPython agree.

## Rejected

```python
def main() -> None:
    grid = [[0]] * 3
    print(grid)


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    grid = [[0] for _ in range(3)]
    print(grid)


if __name__ == "__main__":
    main()
```
