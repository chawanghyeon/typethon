# unreachable-pattern

A `case` whose values all reach an earlier case can never run: it follows `case _:` or a capture, repeats a literal, or lists members already covered. Remove it or move it before the case that covers it.

## Rejected

```python
def main() -> None:
    n = 2
    match n:
        case 1:
            print("one")
        case 1:
            print("one again")
        case _:
            print("other")


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    n = 2
    match n:
        case 1:
            print("one")
        case _:
            print("other")


if __name__ == "__main__":
    main()
```
