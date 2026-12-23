# invalid-loop

A `for` loop iterates a list, set, dict, str, bytes, a tuple whose items share one type, `range`, `enumerate`, `zip`, `reversed`, a file, an iterator or an object with `__iter__`, and binds plain variables or a tuple of them, which may hold tuples. An async generator is looped over with `async for`, and `break` and `continue` stand inside a loop.

## Rejected

```python
def main() -> None:
    xs = [1]
    for xs[0] in [2]:
        pass
    print(xs)


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    xs = [1]
    for x in [2]:
        xs[0] = x
    print(xs)


if __name__ == "__main__":
    main()
```
