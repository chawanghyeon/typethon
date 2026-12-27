# invalid-syntax

CPython's parser or compiler rejects the program, or the program holds text CPython parses but typethon cannot store: a string with a lone surrogate, which has no UTF-8 encoding.

## Rejected

```python
def area(w: int, w: int) -> int:
    return w * w


def main() -> None:
    print(area(2, 3))


if __name__ == "__main__":
    main()
```

## Accepted

```python
def area(w: int, h: int) -> int:
    return w * h


def main() -> None:
    print(area(2, 3))


if __name__ == "__main__":
    main()
```
