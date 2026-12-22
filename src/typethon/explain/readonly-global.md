# readonly-global

A module-level list, dict, set or object is built once before `main()` runs and lent to every function as a read-only borrow, so no function changes it, moves it out or passes it as `inout`. CPython would show the change to every other function that reads the same object, so a function that needs to change a value takes it as an `inout[...]` parameter, or the value lives in an object that is passed around.

## Rejected

```python
PRIMES = [2, 3, 5]


def main() -> None:
    PRIMES.append(7)
    print(PRIMES)


if __name__ == "__main__":
    main()
```

## Accepted

```python
PRIMES = [2, 3, 5]


def total() -> int:
    result = 0
    for p in PRIMES:
        result += p
    return result


def main() -> None:
    print(total())


if __name__ == "__main__":
    main()
```
