# invalid-call

The call is valid Python that typethon accepts only in one place: `keys()`, `values()` and `items()` only as the iterable of a `for`, a generator only as the argument of a reducing builtin, a property only without `()`.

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
