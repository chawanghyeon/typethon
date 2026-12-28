from collections import deque

CALLS: int = 0


class Job:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __eq__(self, other: object) -> bool:
        global CALLS
        CALLS += 1
        return isinstance(other, Job) and self.name == other.name


def main() -> None:
    jobs: deque[Job] = deque()
    for name in ("a", "b", "c", "b"):
        jobs.append(Job(name))
    jobs.remove(Job("c"))
    print([job.name for job in jobs], CALLS)
    jobs.remove(Job("b"))
    print([job.name for job in jobs], CALLS)
    try:
        jobs.remove(Job("z"))
    except ValueError:
        print("ValueError", CALLS)
    numbers = deque([3, 1, 3])
    numbers.remove(3)
    print(numbers)


if __name__ == "__main__":
    main()
