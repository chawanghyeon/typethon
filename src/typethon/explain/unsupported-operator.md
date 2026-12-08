# unsupported-operator

The operator does not apply to these operand types, as CPython would raise `TypeError`, or the comparison is one typethon does not compile, such as a chained `in`.

## Rejected

```python
def main() -> None:
    s = {1, 2}
    print(s | [3])


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    s = {1, 2}
    print(s | {3})


if __name__ == "__main__":
    main()
```
