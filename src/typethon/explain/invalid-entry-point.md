# invalid-entry-point

A program runs `def main() -> None`. CPython runs it from the `if __name__ == "__main__":` guard, so a program defines `main`, takes no parameters, and ends with exactly one guard that calls only `main()`.

## Rejected

```python
def main() -> None:
    print("hi")
```

## Accepted

```python
def main() -> None:
    print("hi")


if __name__ == "__main__":
    main()
```
