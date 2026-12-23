# limit-exceeded

A module constant is evaluated at compile time, and its value would hold more than 2**20 characters or items, or the program nests more deeply than the compiler can follow. Build a large value at run time, inside a function.

## Rejected

```python
X = "ab" * 1000000


def main() -> None:
    print(len(X))


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    x = "ab" * 1000000
    print(len(x))


if __name__ == "__main__":
    main()
```
