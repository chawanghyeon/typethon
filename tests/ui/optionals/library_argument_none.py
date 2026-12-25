import math
import os


def cache_folder() -> str:
    return os.path.join(os.getenv("HOME"), "cache")


def root_of(size: float | None) -> float:
    return math.sqrt(size)


def main() -> None:
    print(cache_folder().endswith("cache"), root_of(9.0))


if __name__ == "__main__":
    main()
