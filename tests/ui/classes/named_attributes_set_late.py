from typing import Self

from typethon import inout


class Job:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def run(self: inout[Self]) -> None:
        self.result = self.name + " done"


def fallback(text: str) -> str:
    print("asked", text)
    return text


def status(job: Job) -> str:
    if hasattr(job, "result"):
        return "finished"
    return "waiting: " + job.name


def main() -> None:
    job = Job("copy")
    print(getattr(job, "result", "pending"))
    print(getattr(job, "name", fallback("name")))
    print(getattr(job, "other", fallback("other")))
    job.run()
    print(status(job))


if __name__ == "__main__":
    main()
