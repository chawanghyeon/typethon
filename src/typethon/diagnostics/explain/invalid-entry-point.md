# invalid-entry-point

CPython runs a program from its `if __name__ == "__main__":` guard, so a program that defines `main` ends with exactly one guard, after every definition it uses. The guard may hold any statements, such as `main()`, `sys.exit(main())` or `asyncio.run(main())`. A program without `main` may leave the guard out, and then runs its top-level statements. The guard of a FastAPI server calls only `uvicorn.run(app)`.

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
