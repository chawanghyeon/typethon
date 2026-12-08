# missing-annotation

Every parameter and return value is annotated, and an empty `[]`, `{}` or `set()` needs an annotation or a first item, so that each value has one type before the body is compiled.

## Rejected

```python
def main() -> None:
    xs = []
    print(len(xs))


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    xs: list[int] = []
    print(len(xs))


if __name__ == "__main__":
    main()
```
