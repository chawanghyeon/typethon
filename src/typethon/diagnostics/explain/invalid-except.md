# invalid-except

`except` names an exception class or a tuple of them. A bare `except:` also catches `KeyboardInterrupt` and `SystemExit` in CPython, so write `except Exception:` to catch every error of the program, or `except BaseException:` to catch what the bare one does. An `except*` clause names the classes of the exceptions inside a group, and no `return`, `break` or `continue` leaves it, because another clause may still have to run: set a variable there and leave after the `try`.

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
