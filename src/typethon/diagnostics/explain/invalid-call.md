# invalid-call

The call is valid Python that typethon accepts only in some places: `keys()`, `values()`, `items()`, `range`, `zip` and `map` only where a `for`, a comprehension or a function such as `list` or `sum` reads them, a generator expression only as an argument of such a function, a `@contextmanager` function only in a `with`, and `type(x)` only as `type(x).__name__`. A property is read without `()`, which call the function it gives, and CPython itself refuses to build an abstract class or a protocol.

## Rejected

```python
def main() -> None:
    d = {"a": 1}
    ks = d.keys()
    print(ks)


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    d = {"a": 1}
    for k in d.keys():
        print(k)


if __name__ == "__main__":
    main()
```
