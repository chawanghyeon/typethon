# borrowed-mutation

The variable borrows a field or a list element, as a loop variable or `x = xs[0]` does, so a change through it would change the list in CPython but not here. Change the element through the list.

## Rejected

```python
def main() -> None:
    rows = [[1], [2]]
    for row in rows:
        row = [0]
    print(rows)


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    rows = [[1], [2]]
    for i in range(len(rows)):
        rows[i] = [0]
    print(rows)


if __name__ == "__main__":
    main()
```
