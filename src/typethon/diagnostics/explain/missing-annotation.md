# missing-annotation

Every parameter is annotated, except that a parameter of a top-level function takes the type that every call passes, or the type of the written parameters its body passes it to, when no default is given and the program is not an extension module, and an empty `[]`, `{}` or `set()` needs an annotation or a first item, so that each value has one type before the body is compiled. A return annotation may be left out of a function or method, whose type is then the type of its `return value`s, a union when they differ, or `Iterator[T]` or `AsyncIterator[T]` of the type of its first `yield`, except in an extension module, on a decorated function, on `__enter__` and `__exit__`, on a protocol or abstract method, on a generic function or a method of a generic class, and where a call is used before a `return` of its own gives its type, as in a recursive call above the first `return value`.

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
