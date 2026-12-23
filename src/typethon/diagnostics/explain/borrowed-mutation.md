# borrowed-mutation

A loop variable borrows its list element, so it takes no new value inside the loop: store the value in the list, or give it another name. A change in place, such as `row.append(0)` or `p.x = 1`, is accepted and reaches the list. A list that only borrows its items, as `[u for u in users if u.active]` does, takes no new items either, and a name holds either such a list or one that owns its items.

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
