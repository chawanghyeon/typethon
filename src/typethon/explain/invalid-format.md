# invalid-format

An f-string field takes only `!s` and `!r`, and a format spec CPython accepts for the field's type; a value with no format of its own takes `!s` before its spec.

## Rejected

```python
def main() -> None:
    s = "a"
    print(f"{s!a}")


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    s = "a"
    print(f"{s!r}")


if __name__ == "__main__":
    main()
```
