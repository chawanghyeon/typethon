import asyncio

LOG: list[str] = []


async def _work(name: str) -> None:
    global LOG
    LOG.append(f"{name} begins")
    await asyncio.sleep(0)
    LOG.append(f"{name} ends")


def start(name: str) -> str:
    try:
        asyncio.create_task(_work(name))
    except RuntimeError as e:
        return str(e)
    return "started"


def log() -> list[str]:
    return LOG.copy()


def main() -> None:
    print("module")


if __name__ == "__main__":
    main()
