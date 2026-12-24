# missing-annotation

Every parameter, result and field has a written type, so that a call and a read are checked against the first line of a function or a class without reading its body. `typethon check --fix` writes the type that the calls pass, that the `return`s give or that the field holds; it writes nothing where the calls of a function pass different types, or where neither a call, a default, a typed function it is handed to nor a typed field it is stored in tells the type. A local variable needs no type, but an empty `[]`, `{}` or `set()` needs an annotation or a first item, because each value has one type before the body is compiled.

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
