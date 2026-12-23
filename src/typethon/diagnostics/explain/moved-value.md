# moved-value

Putting a list, dict, set or object into another container or object, or passing it to an `own` parameter, moves it: the old name no longer holds it. In CPython both places would hold the same object, so typethon asks for a copy where the value is still needed. After `d[k] = item`, `self.last = item` or `rows.append(item)`, `check --fix` goes on with the same object instead: it writes `item = d[k]`, `item = self.last` or `item = rows[-1]` on the next line. `ys = xs` alone does not move a value that is used again: both names then show one object.

## Rejected

```python
def main() -> None:
    xs = [1]
    rows = [xs]
    rows.append([2])
    print(xs, rows)


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    xs = [1]
    rows = [xs.copy()]
    rows.append([2])
    print(xs, rows)


if __name__ == "__main__":
    main()
```
