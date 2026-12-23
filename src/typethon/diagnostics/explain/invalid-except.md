# invalid-except

`except` names an exception class or a tuple of them. A bare `except:` also catches `KeyboardInterrupt` and `SystemExit` in CPython, so write `except Exception:` to catch every error of the program.

## Rejected

```python
def main() -> None:
    try:
        print([1][2])
    except:
        print("missing")


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    try:
        print([1][2])
    except IndexError:
        print("missing")


if __name__ == "__main__":
    main()
```
