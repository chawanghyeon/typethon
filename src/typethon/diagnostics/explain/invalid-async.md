# invalid-async

A coroutine is written in a shape typethon does not compile. A call of an `async def` makes a frame that must stay where its first poll finds it, so it is only awaited, or passed to `asyncio.create_task`, `asyncio.gather` or `asyncio.wait_for`: a call that nothing awaits, a coroutine stored in a variable, `await` outside an `async def`, `asyncio.run` outside the `if __name__ == "__main__":` guard, an `async def` written as `__init__` or a property, an async generator that borrows what it cleans up with, and a task whose parameters borrow a value that is not a module value, as a nested `async def` that reads a list of the function around it does. Tasks share module values only: move the value to the top of the file, or hand it over as `own[...]` to the one task that uses it.

## Rejected

```python
import asyncio


async def fetch(n: int) -> int:
    await asyncio.sleep(0)
    return n


async def main() -> None:
    fetch(1)
    print("done")


if __name__ == "__main__":
    asyncio.run(main())
```

## Accepted

```python
import asyncio


async def fetch(n: int) -> int:
    await asyncio.sleep(0)
    return n


async def main() -> None:
    print(await fetch(1))


if __name__ == "__main__":
    asyncio.run(main())
```
