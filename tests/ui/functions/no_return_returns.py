from typing import NoReturn


def stop(code: int) -> NoReturn:
    if code == 0:
        return
    raise ValueError("stop")


def main() -> None:
    stop(1)


if __name__ == "__main__":
    main()
