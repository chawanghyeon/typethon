from typing import Literal


def run(mode: Literal["fast", "slow"]) -> str:
    return mode


def main() -> None:
    text = "fast" + ""
    print(run(text))
    print(run("other"))


if __name__ == "__main__":
    main()
