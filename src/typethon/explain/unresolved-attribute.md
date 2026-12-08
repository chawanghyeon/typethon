# unresolved-attribute

The type has no such field or method: a tuple has no `count` here, a dict no `clear`, and a class only the fields and methods it declares.

## Rejected

```python
def main() -> None:
    t = (1, 2, 1)
    print(t.count(1))


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    xs = [1, 2, 1]
    print(xs.count(1))


if __name__ == "__main__":
    main()
```
