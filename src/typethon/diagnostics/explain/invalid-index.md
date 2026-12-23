# invalid-index

The index has a type the container does not take: the index of a list, str or `tuple[T, ...]` is an int, a dict key has the dict's key type, and the index of a tuple of fixed length is an int literal, so each item keeps its own type.

## Rejected

```python
def main() -> None:
    t = (1, "a")
    i = 0
    print(t[i])


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    t = (1, "a")
    print(t[0])


if __name__ == "__main__":
    main()
```
