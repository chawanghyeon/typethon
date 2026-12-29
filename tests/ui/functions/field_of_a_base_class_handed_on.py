class Job:
    def __init__(self, name: str, cost: int) -> None:
        self.name = name
        self.cost = cost

    def run(self, now: int) -> int:
        return now + self.cost


class SlowJob(Job):
    def run(self, now: int) -> int:
        return now + 2 * self.cost


def line(name, cost):
    return f"{name}:{cost}"


def listed(jobs: list[Job]) -> list[str]:
    return [line(job.name, job.cost) for job in jobs]


def main() -> None:
    print(listed([Job("a", 1), SlowJob("b", 2)]))


if __name__ == "__main__":
    main()
