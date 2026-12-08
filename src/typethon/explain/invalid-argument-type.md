# invalid-argument-type

An argument has a type the parameter does not take.

## Rejected

```python
def main() -> None:
    print(set(5))


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    print(set([5]))


if __name__ == "__main__":
    main()
```
