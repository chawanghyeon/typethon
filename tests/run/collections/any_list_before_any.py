import copy
from typing import Any


def with_first(note: str, history: list[dict[str, Any]]) -> int:
    whole = [{"role": "system", "text": note}] + copy.deepcopy(history)  # noqa: RUF005
    print(whole[0]["role"], whole[-1])
    return len(whole)


def main() -> None:
    history: list[dict[str, Any]] = [{"role": "user", "tokens": 7}]
    print(with_first("be brief", history))


if __name__ == "__main__":
    main()
