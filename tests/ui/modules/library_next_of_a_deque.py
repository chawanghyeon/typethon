from collections import deque


def main() -> None:
    queue: deque[int] = deque([1, 2])
    print(next(queue))


if __name__ == "__main__":
    main()
