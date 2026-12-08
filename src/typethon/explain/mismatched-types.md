# mismatched-types

The items of a list, set or dict display, or both branches of a conditional expression, must share one type.

## Rejected

```python
def main() -> None:
    xs = [1, "a"]
    print(xs)


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    xs = [1, 2]
    print(xs)


if __name__ == "__main__":
    main()
```
