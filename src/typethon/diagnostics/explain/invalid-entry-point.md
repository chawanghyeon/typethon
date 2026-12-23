# invalid-entry-point

A program with `def main() -> None` runs it. CPython runs it from the `if __name__ == "__main__":` guard, so `main` takes no parameters and the program ends with exactly one guard that calls only `main()`, or `asyncio.run(main())` when `main` is an `async def`. A program without `main` runs its top-level statements and has no guard, and the guard of a FastAPI server calls only `uvicorn.run(app)`.

## Rejected

```python
def main() -> None:
    print("hi")
```

## Accepted

```python
def main() -> None:
    print("hi")


if __name__ == "__main__":
    main()
```
