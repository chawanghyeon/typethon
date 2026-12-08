# moved-value

Assigning a list, dict, set or object, or passing it to an `own` parameter, moves it: the old name no longer holds it. In CPython both names would hold the same object, so typethon asks for a copy where the value is still needed.

## Rejected

```python
def main() -> None:
    xs = [1]
    ys = xs
    ys.append(2)
    print(xs)


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    xs = [1]
    ys = xs.copy()
    ys.append(2)
    print(xs)


if __name__ == "__main__":
    main()
```
