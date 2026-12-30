from typing import NoReturn


def stop(why: str) -> NoReturn:
    raise ValueError(why)


def pick(k: int) -> str:
    x = "a" if k == 1 else stop("no")
    return x




def main() -> None:
    print(pick(1))


if __name__ == "__main__":
    main()
