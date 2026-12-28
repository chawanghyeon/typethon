from typing import Dict, List, Literal


def total(rows: "List[int]", seen: "Dict[str, List[int]]") -> "List[int]":
    return [sum(rows), *seen["all"]]


def kind(name: Literal["List", "Dict"]) -> str:
    return name


def main() -> None:
    seen: Dict[str, List[int]] = {"all": [4]}
    print(total([1, 2, 3], seen), kind("List"))


if __name__ == "__main__":
    main()
