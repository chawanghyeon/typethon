# invalid-loop

A `for` loop iterates a list, set, str, dict, `range`, `enumerate` or `zip`, and binds plain variables or a tuple of them.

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
