# borrow-conflict

A value is changed while something still reads it: a loop over a list or dict that the body changes, or two arguments of one call that borrow the same value and one of them changes it. CPython raises or skips items when a loop's container changes.

## Rejected

```python
def main() -> None:
    d = {"a": 1}
    for k in d:
        d["b"] = 2
    print(d)


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    d = {"a": 1}
    for k in list(d):
        d["b"] = 2
    print(d)


if __name__ == "__main__":
    main()
```
