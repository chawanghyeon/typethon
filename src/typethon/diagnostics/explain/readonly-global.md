# readonly-global

A function that changes a module-level list, dict, set or object, in place or by a new value, says so with `global NAME`, as a parameter that is changed says `inout[...]`.

A module-level list, dict, set or object is one value that every function reaches by name, so no function takes it away: storing it in another object would leave the module without it, where CPython would share it. Copy it, or read what is needed from it. A function may return it or a part of it as `-> borrow[...]`, because the caller then only borrows it. When the caller changes what it was lent, the lending function names the module value in `global`.

## Rejected

```python
PRIMES = [2, 3, 5]


def primes() -> list[list[int]]:
    return [PRIMES]


def main() -> None:
    print(primes())


if __name__ == "__main__":
    main()
```

## Accepted

```python
PRIMES = [2, 3, 5]


def primes() -> list[list[int]]:
    return [PRIMES.copy()]


def main() -> None:
    global PRIMES
    PRIMES.append(7)
    print(primes())


if __name__ == "__main__":
    main()
```
