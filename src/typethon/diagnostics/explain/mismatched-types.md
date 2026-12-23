# mismatched-types

The items of a list, set or dict display, or both branches of a conditional expression, must share one type, unless an annotation names a type that holds them all, as `xs: list[int | str] = [1, "a"]` does.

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
