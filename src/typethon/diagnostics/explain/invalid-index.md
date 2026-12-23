# invalid-index

The index has a type the container does not take: a list or str index is an int, and a tuple index is an int literal, so each item keeps its own type.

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
