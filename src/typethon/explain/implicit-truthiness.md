# implicit-truthiness

A condition must be a bool, and `and` and `or` take bools. CPython tests any value for truth, so `if n:` is false for 0 as well as for None; writing the comparison says which one is meant.

## Rejected

```python
def main() -> None:
    n = 3
    if n:
        print(n)


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    n = 3
    if n != 0:
        print(n)


if __name__ == "__main__":
    main()
```
